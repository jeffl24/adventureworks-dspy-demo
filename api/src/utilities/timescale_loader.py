import pandas as pd
from sqlalchemy import create_engine
from datetime import datetime
from dateutil.relativedelta import relativedelta
from itertools import islice
import argparse
import json
import math


def chunks(lst, n):
    """Yield successive n-sized chunks from lst."""
    for i in range(0, len(lst), n):
        yield lst[i : i + n]


def load_data(config, month, db_url, batch_size=20, progress_callback=None):
    """
    Loads data from the Timescale DB for the specified end month and the previous month.
    Aggregates data into 1-hour bins using multiple statistics (median, mean, P25, P75, P95) for each metric.
    Processes all batches for the first table, then all for the second table to potentially improve cache retention in PostgreSQL.

    :param config: List of dictionaries with metric configurations.
    :param month: datetime object for the primary month of data to load.
    :param db_url: Database connection URL.
    :param batch_size: Number of tag_ids to process per batch.
    :param progress_callback: Optional callback function to report progress (0-20%).
    :return: Pandas DataFrame with hourly statistics. For each sensor:
             - Original column name contains median values (e.g., "RO A Feed Flow")
             - " Mean" suffix for mean values (e.g., "RO A Feed Flow Mean")
             - " P25" suffix for 25th percentile values (e.g., "RO A Feed Flow P25")
             - " P75" suffix for 75th percentile values (e.g., "RO A Feed Flow P75")
             - " P95" suffix for 95th percentile values (e.g., "RO A Feed Flow P95")
    """
    prev_date = month - relativedelta(months=1)

    print("Generating table names...")
    table1 = f"public.sqlt_data_1_{prev_date.year}_{prev_date.month:02d}"
    table2 = f"public.sqlt_data_1_{month.year}_{month.month:02d}"
    print(f"Tables to load: {table1}, {table2}")

    print("Extracting tag_ids and name map...")
    tag_ids = [item["tagId"] for item in config]
    name_map = {item["tagId"]: item["name"] for item in config}
    num_tags = len(tag_ids)
    num_batches = math.ceil(num_tags / batch_size)
    print(
        f"Total tags: {num_tags}, Batch size: {batch_size}, Number of batches per table: {num_batches}"
    )

    # Create SQL query template for a single table
    sql_template = """
    SELECT tagid, time_bucket('1 hour', ts) as hour, 
           percentile_cont(0.25) WITHIN GROUP (ORDER BY floatvalue) as p25_value,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY floatvalue) as median_value,
           percentile_cont(0.75) WITHIN GROUP (ORDER BY floatvalue) as p75_value,
           percentile_cont(0.95) WITHIN GROUP (ORDER BY floatvalue) as p95_value,
           avg(floatvalue) as mean_value
    FROM (
        SELECT tagid, floatvalue, to_timestamp(t_stamp / 1000.0) as ts 
        FROM {table} 
        WHERE tagid IN %(tag_ids)s
    ) sub
    GROUP BY tagid, hour
    ORDER BY hour, tagid
    """

    print("Connecting to database...")
    engine = create_engine(db_url)
    print("Database connection established.")

    # Load data for table1 in batches
    print(f"Starting load for {table1}...")
    dfs_table1 = []
    for i, batch in enumerate(chunks(tag_ids, batch_size), 1):
        print(f"Processing batch {i}/{num_batches} for {table1}...")
        params = {"tag_ids": tuple(batch)}
        sql1 = sql_template.format(table=table1)
        df_batch1 = pd.read_sql(sql1, engine, params=params)
        print(f"Batch {i} loaded, shape: {df_batch1.shape}")
        dfs_table1.append(df_batch1)

        # Report progress for table1 batches (0% to 10%)
        if progress_callback and num_batches > 0:
            progress = int((i / num_batches) * 10)
            try:
                progress_callback(progress)
            except Exception as e:
                print(f"Progress callback failed: {e}")

    # Concatenate table1 batches
    print(f"Concatenating batches for {table1}...")
    if dfs_table1:
        df_table1 = pd.concat(dfs_table1, ignore_index=True)
        print(f"{table1} concatenated, shape: {df_table1.shape}")
    else:
        df_table1 = pd.DataFrame(
            columns=[
                "tagid",
                "hour",
                "p25_value",
                "median_value",
                "p75_value",
                "p95_value",
                "mean_value",
            ]
        )
        print(f"{table1} is empty.")

    # Load data for table2 in batches
    print(f"Starting load for {table2}...")
    dfs_table2 = []
    for i, batch in enumerate(chunks(tag_ids, batch_size), 1):
        print(f"Processing batch {i}/{num_batches} for {table2}...")
        params = {"tag_ids": tuple(batch)}
        sql2 = sql_template.format(table=table2)
        df_batch2 = pd.read_sql(sql2, engine, params=params)
        print(f"Batch {i} loaded, shape: {df_batch2.shape}")
        dfs_table2.append(df_batch2)

        # Report progress for table2 batches (10% to 20%)
        if progress_callback and num_batches > 0:
            progress = 10 + int((i / num_batches) * 10)
            try:
                progress_callback(progress)
            except Exception as e:
                print(f"Progress callback failed: {e}")

    # Concatenate table2 batches
    print(f"Concatenating batches for {table2}...")
    if dfs_table2:
        df_table2 = pd.concat(dfs_table2, ignore_index=True)
        print(f"{table2} concatenated, shape: {df_table2.shape}")
    else:
        df_table2 = pd.DataFrame(
            columns=[
                "tagid",
                "hour",
                "p25_value",
                "median_value",
                "p75_value",
                "p95_value",
                "mean_value",
            ]
        )
        print(f"{table2} is empty.")

    # Concatenate data from both tables
    print("Concatenating data from both tables...")
    df = pd.concat([df_table1, df_table2], ignore_index=True)
    print(f"Combined data shape: {df.shape}")

    # Aggregate to handle possible duplicates at boundaries
    print("Aggregating to merge any overlapping hours...")
    df = (
        df.groupby(["tagid", "hour"])
        .agg(
            {
                "p25_value": "median",
                "median_value": "median",
                "p75_value": "median",
                "p95_value": "max",
                "mean_value": "mean",
            }
        )
        .reset_index()
    )
    print(f"Aggregated data shape: {df.shape}")

    # Map tagid to name
    print("Mapping tagid to names...")
    df["name"] = df["tagid"].map(name_map)

    # Create multi-statistic pivot with suffixed column names
    print("Pivoting dataframe with multiple statistics...")

    # Create separate pivots for each statistic
    pivot_median = df.pivot(index="hour", columns="name", values="median_value")
    pivot_mean = df.pivot(index="hour", columns="name", values="mean_value")
    pivot_p25 = df.pivot(index="hour", columns="name", values="p25_value")
    pivot_p75 = df.pivot(index="hour", columns="name", values="p75_value")
    pivot_p95 = df.pivot(index="hour", columns="name", values="p95_value")

    # Keep median as original column names for ease of use
    # Add suffixes for all other statistics
    pivot_mean.columns = [f"{col} Mean" for col in pivot_mean.columns]
    pivot_p25.columns = [f"{col} P25" for col in pivot_p25.columns]
    pivot_p75.columns = [f"{col} P75" for col in pivot_p75.columns]
    pivot_p95.columns = [f"{col} P95" for col in pivot_p95.columns]

    # Combine all statistics into single DataFrame (median first for original names)
    pivot_df = pd.concat(
        [pivot_median, pivot_mean, pivot_p25, pivot_p75, pivot_p95],
        axis=1,
    )
    print(f"Pivoted dataframe shape: {pivot_df.shape}")
    print(
        f"Available columns: {len(pivot_df.columns)} ({len(pivot_df.columns)//5} sensors × 5 statistics)"
    )

    return pivot_df


def main():
    parser = argparse.ArgumentParser(
        description="Load data from Timescale DB and print statistics."
    )
    parser.add_argument("db_url", type=str, help="Database connection string")
    parser.add_argument("end_month", type=str, help="End month in YYYY-MM format")
    parser.add_argument(
        "batch_size", type=int, help="Batch size for processing tag_ids"
    )
    parser.add_argument(
        "config_file", type=str, help="Path to the JSON configuration file"
    )

    args = parser.parse_args()

    # Load config from JSON file
    print("Loading configuration...")
    with open(args.config_file, "r") as f:
        config = json.load(f)
    print(f"Configuration loaded, {len(config)} metrics found.")

    # Load the data
    df = load_data(config, args.end_month, args.db_url, args.batch_size)

    # Print basic statistics and info
    print("DataFrame Shape:", df.shape)
    print("\nDataFrame Info:")
    df.info()
    print("\nDataFrame Description:")
    print(df.describe())
    print("\nFirst 5 rows:")
    print(df.head())
    print("\nLast 5 rows:")
    print(df.tail())


if __name__ == "__main__":
    main()
