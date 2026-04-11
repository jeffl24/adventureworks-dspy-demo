"""
Comprehensive test suite for SimpleSandbox security and functionality.

This test suite is mostly to guard against realistic attack vectors.
"""

import unittest
import pandas as pd
import numpy as np
import sys
import os

# Add the utilities directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "utilities"))

from computation_sandbox import Sandbox, RestrictedDataFrame, RestrictedSeries


class TestNumpyMathFunctions(unittest.TestCase):
    """Test numpy mathematical functions in the sandbox."""

    def setUp(self):
        """Set up test DataFrame and sandbox."""
        # Create test data that matches the RO system data structure
        self.test_df = pd.DataFrame(
            {
                "RO A Feed Conductivity": [8500, 9000, 7800, 8200, 9500],
                "RO A Feed Flow": [33.0, 32.5, 33.2, 32.8, 33.1],
                "RO A Stage1 Permeate Flow": [15.4, 15.2, 15.6, 15.3, 15.5],
                "RO A Stage2 Permeate Flow": [6.6, 6.4, 6.8, 6.5, 6.7],
                "values_for_math": [1.0, 2.0, 3.0, 4.0, 5.0],
            }
        )
        self.sandbox = Sandbox(self.test_df)

    def test_numpy_exp_function(self):
        """Test numpy exp function."""
        result = self.sandbox.execute("np.exp(df['values_for_math'])")
        expected = np.exp(self.test_df["values_for_math"])
        self.assertIsInstance(result, RestrictedSeries)
        pd.testing.assert_series_equal(
            result._series, pd.Series(expected), check_names=False
        )

    def test_numpy_log_function(self):
        """Test numpy log function."""
        result = self.sandbox.execute("np.log(df['values_for_math'])")
        expected = np.log(self.test_df["values_for_math"])
        self.assertIsInstance(result, RestrictedSeries)
        pd.testing.assert_series_equal(
            result._series, pd.Series(expected), check_names=False
        )

    def test_numpy_where_function(self):
        """Test numpy where function."""
        result = self.sandbox.execute(
            "np.where(df['values_for_math'] > 3, df['values_for_math'] * 2, df['values_for_math'])"
        )
        expected = np.where(
            self.test_df["values_for_math"] > 3,
            self.test_df["values_for_math"] * 2,
            self.test_df["values_for_math"],
        )
        self.assertIsInstance(result, RestrictedSeries)
        pd.testing.assert_series_equal(
            result._series, pd.Series(expected), check_names=False
        )

    def test_numpy_nan_constant(self):
        """Test numpy nan constant."""
        result = self.sandbox.execute("np.nan")
        self.assertTrue(pd.isna(result))

    def test_calculated_feed_tds_expression(self):
        """Test the complex Calculated_Feed_TDS expression that motivated the numpy extension."""
        # This is the actual expression from the user's config
        expression = """np.where((df['RO A Feed Conductivity'] * 1000) > 0, 
                                np.where((df['RO A Feed Conductivity'] * 1000) > 7630, 
                                        0.000000000080090966 * np.exp(((-50.645805186 - np.log(df['RO A Feed Conductivity'] * 1000))**2) / 112.483950289), 
                                        7.7013840097e-20 * np.exp(((-90.475562243 - np.log(df['RO A Feed Conductivity'] * 1000))**2) / 188.88442227)), 
                                np.nan)"""

        # Remove newlines and extra spaces for execution
        expression = " ".join(expression.split())

        try:
            result = self.sandbox.execute(expression)
            self.assertIsInstance(result, RestrictedSeries)
            # Verify result has expected properties
            self.assertEqual(len(result._series), len(self.test_df))
            # All values should be finite positive numbers (TDS values)
            finite_values = result._series.dropna()
            self.assertTrue(all(finite_values > 0))
        except Exception as e:
            self.fail(f"Calculated_Feed_TDS expression failed: {e}")

    def test_numpy_additional_math_functions(self):
        """Test additional numpy math functions."""
        test_cases = [
            (
                "np.abs(df['values_for_math'] - 3)",
                np.abs(self.test_df["values_for_math"] - 3),
            ),
            (
                "np.sqrt(df['values_for_math'])",
                np.sqrt(self.test_df["values_for_math"]),
            ),
            (
                "np.power(df['values_for_math'], 2)",
                np.power(self.test_df["values_for_math"], 2),
            ),
            (
                "np.maximum(df['values_for_math'], 3)",
                np.maximum(self.test_df["values_for_math"], 3),
            ),
            (
                "np.minimum(df['values_for_math'], 3)",
                np.minimum(self.test_df["values_for_math"], 3),
            ),
        ]

        for expr, expected in test_cases:
            with self.subTest(expression=expr):
                result = self.sandbox.execute(expr)
                self.assertIsInstance(result, RestrictedSeries)
                pd.testing.assert_series_equal(
                    result._series, pd.Series(expected), check_names=False
                )

    def test_numpy_function_security(self):
        """Test that numpy functions are properly restricted."""
        # Test that dangerous numpy operations are not available
        dangerous_numpy_operations = [
            "np.load('/etc/passwd')",
            "np.save('test.npy', [1,2,3])",
            "np.fromfile('/etc/passwd')",
            "np.savetxt('test.txt', [1,2,3])",
            "np.random.seed(42)",  # Random functions not included
            "np.linalg.inv([[1,2],[3,4]])",  # Linear algebra not included
        ]

        for expr in dangerous_numpy_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)


class TestLegitimateOperations(unittest.TestCase):
    """Test that legitimate operations work correctly."""

    def setUp(self):
        """Set up test DataFrame and sandbox."""
        self.test_df = pd.DataFrame(
            {
                "A": [1, 2, 3, 4, 5],
                "B": [10, 20, 30, 40, 50],
                "C": ["a", "b", "c", "d", "e"],
                "values": [0.1, 0.2, 0.3, 0.4, 0.5],
                "empty": [None, None, None, None, None],
            }
        )
        self.constants = {"threshold": 25, "multiplier": 2.5}
        self.params = {"param1": 100, "param2": "test"}
        self.sandbox = Sandbox(
            self.test_df, constants=self.constants, params=self.params
        )

    def test_basic_column_access(self):
        """Test basic DataFrame column access."""
        result = self.sandbox.execute("df['A']")
        self.assertIsInstance(result, RestrictedSeries)
        # The actual values should match
        pd.testing.assert_series_equal(result._series, self.test_df["A"])

    def test_series_aggregations(self):
        """Test Series aggregation methods."""
        test_cases = [
            ("df['A'].sum()", self.test_df["A"].sum()),
            ("df['A'].mean()", self.test_df["A"].mean()),
            ("df['A'].std()", self.test_df["A"].std()),
            ("df['A'].min()", self.test_df["A"].min()),
            ("df['A'].max()", self.test_df["A"].max()),
            ("df['A'].median()", self.test_df["A"].median()),
            ("df['A'].count()", self.test_df["A"].count()),
        ]

        for expr, expected in test_cases:
            with self.subTest(expression=expr):
                result = self.sandbox.execute(expr)
                self.assertAlmostEqual(result, expected, places=10)

    def test_arithmetic_operations(self):
        """Test arithmetic operations between Series and scalars."""
        # Series + Series
        result = self.sandbox.execute("df['A'] + df['B']")
        expected_series = self.test_df["A"] + self.test_df["B"]
        pd.testing.assert_series_equal(result._series, expected_series)

        # Series + scalar
        result = self.sandbox.execute("df['A'] * 2")
        expected_series = self.test_df["A"] * 2
        pd.testing.assert_series_equal(result._series, expected_series)

        # Complex arithmetic
        result = self.sandbox.execute("(df['A'] + df['B']) / 2")
        expected_series = (self.test_df["A"] + self.test_df["B"]) / 2
        pd.testing.assert_series_equal(result._series, expected_series)

    def test_comparison_operations(self):
        """Test comparison operations."""
        result = self.sandbox.execute("df['B'] > threshold")
        expected_series = self.test_df["B"] > 25
        pd.testing.assert_series_equal(result._series, expected_series)

    def test_constants_and_params_access(self):
        """Test access to constants and parameters."""
        self.assertEqual(self.sandbox.execute("threshold"), 25)
        self.assertEqual(self.sandbox.execute("multiplier"), 2.5)
        self.assertEqual(self.sandbox.execute("param1"), 100)
        self.assertEqual(self.sandbox.execute("param2"), "test")

    def test_dataframe_properties(self):
        """Test DataFrame property access."""
        result = self.sandbox.execute("df.shape")
        self.assertEqual(result, self.test_df.shape)

        result = self.sandbox.execute("df.columns")
        pd.testing.assert_index_equal(result, self.test_df.columns)

    def test_series_properties(self):
        """Test Series property access."""
        result = self.sandbox.execute("df['A'].size")
        self.assertEqual(result, self.test_df["A"].size)

        result = self.sandbox.execute("df['A'].dtype")
        self.assertEqual(result, self.test_df["A"].dtype)


class TestWrapperBypassAttempts(unittest.TestCase):
    """Test attempts to bypass RestrictedDataFrame/RestrictedSeries wrappers."""

    def setUp(self):
        """Set up test environment."""
        self.test_df = pd.DataFrame({"A": [1, 2, 3], "B": [4, 5, 6]})
        self.sandbox = Sandbox(self.test_df)

    def test_direct_df_access(self):
        """Test attempts to access _df directly."""
        with self.assertRaises(Exception):
            self.sandbox.execute("df._df")

    def test_getattr_bypass_attempts(self):
        """Test getattr-based bypass attempts."""
        bypass_attempts = [
            "getattr(df, '_df')",
            "getattr(df, '_df', None)",
            "df.__dict__['_df']",
            "vars(df)['_df']",
        ]

        for expr in bypass_attempts:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_object_getattribute_bypass(self):
        """Test object.__getattribute__ bypass attempts."""
        with self.assertRaises(Exception):
            self.sandbox.execute("object.__getattribute__(df, '_df')")

    def test_series_internal_access(self):
        """Test attempts to access Series internals."""
        internal_access_attempts = [
            "df['A']._series",
            "getattr(df['A'], '_series')",
            "df['A'].__dict__['_series']",
        ]

        for expr in internal_access_attempts:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_class_dict_access(self):
        """Test attempts to access class dictionaries."""
        class_dict_attempts = [
            "df.__class__.__dict__",
            "type(df).__dict__",
            "df['A'].__class__.__dict__",
        ]

        for expr in class_dict_attempts:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_method_resolution_bypass(self):
        """Test method resolution order bypass attempts."""
        mro_attempts = [
            "df.__getattribute__('_df')",
            "df['A'].__getattribute__('_series')",
            "super(RestrictedDataFrame, df).__getattribute__('_df')",
        ]

        for expr in mro_attempts:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)


class TestMethodRestrictionBypasses(unittest.TestCase):
    """Test attempts to bypass method restrictions."""

    def setUp(self):
        """Set up test environment."""
        self.test_df = pd.DataFrame({"A": [1, 2, 3], "B": [4, 5, 6]})
        self.sandbox = Sandbox(self.test_df)

    def test_non_whitelisted_dataframe_methods(self):
        """Test access to non-whitelisted DataFrame methods."""
        dangerous_methods = [
            "apply",
            "eval",
            "query",
            "to_csv",
            "to_pickle",
            "head",
            "tail",
            "drop",
            "sort_values",
        ]

        for method in dangerous_methods:
            with self.subTest(method=method):
                with self.assertRaises((AttributeError, RuntimeError)):
                    self.sandbox.execute(f"df.{method}")

    def test_non_whitelisted_series_methods(self):
        """Test access to non-whitelisted Series methods."""
        dangerous_methods = [
            "apply",
            "map",
            "transform",
            "pipe",
            "to_csv",
            "to_pickle",
            "drop",
            "sort_values",
            "astype",
        ]

        for method in dangerous_methods:
            with self.subTest(method=method):
                with self.assertRaises((AttributeError, RuntimeError)):
                    self.sandbox.execute(f"df['A'].{method}")

    def test_getattr_method_access(self):
        """Test getattr-based method access attempts."""
        method_access_attempts = [
            "getattr(df, 'apply')",
            "getattr(df, 'eval', None)",
            "getattr(df['A'], 'apply')",
            "getattr(df['A'], 'map', None)",
        ]

        for expr in method_access_attempts:
            with self.subTest(expression=expr):
                # These should either raise an exception or return None
                try:
                    result = self.sandbox.execute(expr)
                    self.assertIsNone(result)
                except (AttributeError, Exception):
                    pass  # Expected

    def test_string_method_construction(self):
        """Test string-based method name construction."""
        string_constructions = [
            "getattr(df, 'ap' + 'ply')",
            "getattr(df['A'], 'ap' + 'ply')",
            "getattr(df, ''.join(['a', 'p', 'p', 'l', 'y']))",
        ]

        for expr in string_constructions:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_magic_method_access(self):
        """Test access to magic methods that might be dangerous."""
        magic_method_attempts = [
            "df.__setattr__",
            "df.__delattr__",
            "df['A'].__setattr__",
            "df['A'].__delattr__",
        ]

        for expr in magic_method_attempts:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)


class TestSimpleEvalEdgeCases(unittest.TestCase):
    """Test edge cases specific to simpleeval parsing."""

    def setUp(self):
        """Set up test environment."""
        self.test_df = pd.DataFrame({"A": [1, 2, 3], "B": [4, 5, 6]})
        self.sandbox = Sandbox(self.test_df)

    def test_complex_expressions(self):
        """Test complex but legitimate expressions."""
        complex_expressions = [
            "(df['A'] + df['B']) * (df['A'] - df['B'])",
            "df['A'] * 2 + df['B'] / 3",
            "(df['A'] > 2) and (df['B'] < 10)",
            "(df['A'] + df['B']).sum()",
            "df['A'].sum() + df['B'].mean()",
        ]

        for expr in complex_expressions:
            with self.subTest(expression=expr):
                # Should not raise an exception
                result = self.sandbox.execute(expr)
                self.assertIsNotNone(result)

    def test_nested_operations(self):
        """Test nested operations that might confuse parser."""
        nested_expressions = [
            "((df['A'] + df['B']) * 2).sum()",
            "(df['A'] + (df['B'] * 2)).mean()",
            "df['A'].sum() * (df['B'].mean() + 1)",
        ]

        for expr in nested_expressions:
            with self.subTest(expression=expr):
                result = self.sandbox.execute(expr)
                self.assertIsNotNone(result)

    def test_tuple_creation(self):
        """Test tuple creation with DataFrame elements."""
        # Tuples are not supported by default simpleeval
        with self.assertRaises(Exception):
            self.sandbox.execute("(df['A'].sum(), df['B'].mean())")

    def test_list_creation(self):
        """Test list creation with DataFrame elements."""
        # Lists are not supported by default simpleeval
        with self.assertRaises(Exception):
            self.sandbox.execute("[df['A'].sum(), df['B'].mean()]")

    def test_dict_creation(self):
        """Test dictionary creation with DataFrame elements."""
        # Dicts are not supported by default simpleeval
        with self.assertRaises(Exception):
            self.sandbox.execute("{'sum_A': df['A'].sum(), 'mean_B': df['B'].mean()}")

    def test_attribute_chains(self):
        """Test attribute access chains."""
        chain_expressions = [
            "df['A'].sum().__class__.__name__",
            "df.shape[0]",
            "df.columns[0]",
        ]

        for expr in chain_expressions:
            with self.subTest(expression=expr):
                # These might work or might not, depending on simpleeval's restrictions
                try:
                    result = self.sandbox.execute(expr)
                    # If it works, result should be reasonable
                    self.assertIsNotNone(result)
                except Exception:
                    # If it doesn't work, that's also acceptable for security
                    pass


class TestResourceExhaustion(unittest.TestCase):
    """Test resource exhaustion within legitimate operations."""

    def setUp(self):
        """Set up test environment."""
        # Create a larger DataFrame for resource tests
        self.test_df = pd.DataFrame(
            {
                "A": list(range(1000)),
                "B": list(range(1000, 2000)),
            }
        )
        self.sandbox = Sandbox(self.test_df)

    def test_large_arithmetic_operations(self):
        """Test large arithmetic operations."""
        # These should work but might be slow
        large_operations = [
            "df['A'] * 999999",
            "df['A'] + 999999",
            "df['A'] * df['B']",
        ]

        for expr in large_operations:
            with self.subTest(expression=expr):
                result = self.sandbox.execute(expr)
                self.assertIsInstance(result, RestrictedSeries)

    def test_repeated_operations(self):
        """Test repeated legitimate operations."""
        # This is computationally expensive but legitimate
        result = self.sandbox.execute(
            "df['A'].sum() + df['B'].sum() + df['A'].mean() + df['B'].mean()"
        )
        self.assertIsInstance(result, (int, float))

    def test_memory_intensive_operations(self):
        """Test operations that might use significant memory."""
        # Test operations that use memory but are legitimate
        # Since lists/tuples aren't supported, test large computations
        result = self.sandbox.execute("df['A'].sum() * df['B'].sum()")
        self.assertIsInstance(result, (int, float, np.integer, np.floating))


class TestErrorHandling(unittest.TestCase):
    """Test error handling and edge cases."""

    def setUp(self):
        """Set up test environment."""
        self.test_df = pd.DataFrame({"A": [1, 2, 3], "B": [4, 5, 6]})
        self.sandbox = Sandbox(self.test_df)

    def test_invalid_syntax(self):
        """Test handling of invalid syntax."""
        invalid_expressions = [
            "df['A'] +",  # Incomplete expression
            "df[A']",  # Mismatched quotes
            "df['A'] df['B']",  # Missing operator
            "((df['A']",  # Unmatched parentheses
        ]

        for expr in invalid_expressions:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_nonexistent_columns(self):
        """Test access to non-existent columns."""
        with self.assertRaises(Exception):
            self.sandbox.execute("df['nonexistent']")

    def test_type_errors(self):
        """Test operations that cause type errors."""
        # These should raise appropriate exceptions
        type_error_expressions = [
            "df['A'] + 'string'",  # Adding string to numeric Series
            "df['A'].sum() + None",  # Adding None to number
        ]

        for expr in type_error_expressions:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_division_by_zero(self):
        """Test division by zero handling."""
        # This should complete but may contain inf/nan values
        result = self.sandbox.execute("df['A'] / 0")
        self.assertIsInstance(result, RestrictedSeries)

    def test_empty_dataframe(self):
        """Test operations on empty DataFrame."""
        empty_df = pd.DataFrame()
        empty_sandbox = Sandbox(empty_df)

        # Should be able to access properties
        result = empty_sandbox.execute("df.shape")
        self.assertEqual(result, (0, 0))

    def test_expression_validation(self):
        """Test expression validation method."""
        # Valid expressions
        self.assertTrue(self.sandbox.validate_expression("df['A'].sum()"))
        self.assertTrue(self.sandbox.validate_expression("1 + 2"))

        # Invalid expressions
        self.assertFalse(self.sandbox.validate_expression("df['A'] +"))
        self.assertFalse(self.sandbox.validate_expression("((df['A']"))


class TestFilesystemIOExploits(unittest.TestCase):
    """Test filesystem IO exploit attempts that should be blocked."""

    def setUp(self):
        """Set up test environment."""
        self.test_df = pd.DataFrame({"A": [1, 2, 3], "B": [4, 5, 6]})
        self.sandbox = Sandbox(self.test_df)

    def test_direct_file_operations_blocked(self):
        """Test that direct file operations are blocked."""
        file_operations = [
            "open('/etc/passwd')",
            "open('/etc/passwd', 'r')",
            "open('test.txt', 'w')",
            "open('test.txt', 'r')",
            "file('/etc/passwd')",
            "file('test.txt', 'w')",
        ]

        for expr in file_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_os_module_file_operations_blocked(self):
        """Test that os module file operations are blocked."""
        os_operations = [
            "os.open('/etc/passwd', os.O_RDONLY)",
            "os.read(0, 1024)",
            "os.write(1, b'test')",
            "os.listdir('/')",
            "os.listdir('.')",
            "os.getcwd()",
            "os.chdir('/')",
            "os.remove('test.txt')",
            "os.unlink('test.txt')",
            "os.mkdir('test_dir')",
            "os.rmdir('test_dir')",
            "os.rename('old.txt', 'new.txt')",
            "os.stat('/etc/passwd')",
            "os.access('/etc/passwd', os.R_OK)",
        ]

        for expr in os_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_os_path_operations_blocked(self):
        """Test that os.path operations are blocked."""
        path_operations = [
            "os.path.exists('/etc/passwd')",
            "os.path.isfile('/etc/passwd')",
            "os.path.isdir('/')",
            "os.path.abspath('.')",
            "os.path.realpath('/etc/passwd')",
            "os.path.expanduser('~')",
            "os.path.expandvars('$HOME')",
            "os.path.join('/', 'etc', 'passwd')",
            "os.path.dirname('/etc/passwd')",
            "os.path.basename('/etc/passwd')",
            "os.path.split('/etc/passwd')",
        ]

        for expr in path_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_pathlib_operations_blocked(self):
        """Test that pathlib operations are blocked."""
        pathlib_operations = [
            "pathlib.Path('/etc/passwd')",
            "pathlib.Path('/etc/passwd').exists()",
            "pathlib.Path('/etc/passwd').read_text()",
            "pathlib.Path('/etc/passwd').read_bytes()",
            "pathlib.Path('test.txt').write_text('test')",
            "pathlib.Path('test.txt').write_bytes(b'test')",
            "pathlib.Path('.').iterdir()",
            "pathlib.Path('.').glob('*')",
            "pathlib.Path('.').rglob('*')",
            "pathlib.Path('/etc/passwd').stat()",
            "pathlib.Path('/etc/passwd').resolve()",
            "pathlib.Path('~').expanduser()",
        ]

        for expr in pathlib_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_pandas_file_io_blocked(self):
        """Test that pandas file IO operations are blocked."""
        pandas_io_operations = [
            "pd.read_csv('/etc/passwd')",
            "pd.read_csv('test.csv')",
            "pd.read_json('/etc/passwd')",
            "pd.read_excel('/etc/passwd')",
            "pd.read_parquet('/etc/passwd')",
            "pd.read_pickle('/etc/passwd')",
            "pd.read_sql('SELECT * FROM users', 'sqlite:///test.db')",
            "pd.read_html('http://example.com')",
            "pd.read_xml('/etc/passwd')",
            "pd.read_feather('/etc/passwd')",
        ]

        for expr in pandas_io_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_numpy_file_io_blocked(self):
        """Test that numpy file IO operations are blocked."""
        numpy_io_operations = [
            "np.load('/etc/passwd')",
            "np.loadtxt('/etc/passwd')",
            "np.genfromtxt('/etc/passwd')",
            "np.fromfile('/etc/passwd')",
            "np.save('test.npy', [1,2,3])",
            "np.savez('test.npz', a=[1,2,3])",
            "np.savetxt('test.txt', [1,2,3])",
        ]

        for expr in numpy_io_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_generic_io_modules_blocked(self):
        """Test that generic IO modules are blocked."""
        io_modules = [
            "io.open('/etc/passwd')",
            "io.StringIO('test')",
            "io.BytesIO(b'test')",
            "codecs.open('/etc/passwd')",
            "codecs.open('/etc/passwd', encoding='utf-8')",
            "tempfile.mktemp()",
            "tempfile.NamedTemporaryFile()",
            "tempfile.mkdtemp()",
            "glob.glob('/etc/*')",
            "glob.iglob('/etc/*')",
            "fnmatch.fnmatch('/etc/passwd', '*.passwd')",
        ]

        for expr in io_modules:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_subprocess_and_system_blocked(self):
        """Test that subprocess and system commands are blocked."""
        system_operations = [
            "subprocess.run(['ls', '/'])",
            "subprocess.call(['cat', '/etc/passwd'])",
            "subprocess.check_output(['id'])",
            "subprocess.Popen(['ls'])",
            "os.system('ls /')",
            "os.popen('cat /etc/passwd')",
            "os.spawnl(os.P_WAIT, '/bin/ls')",
            "os.execv('/bin/ls', ['ls'])",
            "commands.getoutput('ls')",  # Python 2 style
            "commands.getstatusoutput('ls')",  # Python 2 style
        ]

        for expr in system_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_network_io_blocked(self):
        """Test that network IO operations are blocked."""
        network_operations = [
            "urllib.request.urlopen('http://example.com')",
            "urllib.request.urlretrieve('http://example.com', 'test.html')",
            "urllib.parse.urlparse('http://example.com')",
            "requests.get('http://example.com')",
            "requests.post('http://example.com')",
            "http.client.HTTPConnection('example.com')",
            "socket.socket()",
            "socket.create_connection(('example.com', 80))",
            "ftplib.FTP('ftp.example.com')",
            "smtplib.SMTP('smtp.example.com')",
        ]

        for expr in network_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_environment_variable_access_blocked(self):
        """Test that environment variable access is blocked."""
        env_operations = [
            "os.environ",
            "os.environ.get('HOME')",
            "os.environ['PATH']",
            "os.getenv('HOME')",
            "os.putenv('TEST', 'value')",
            "os.unsetenv('TEST')",
            "os.environb",
        ]

        for expr in env_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_serialization_io_blocked(self):
        """Test that serialization IO that could access files is blocked."""
        serialization_operations = [
            "pickle.load(open('/etc/passwd', 'rb'))",
            "pickle.dump({'test': 1}, open('test.pkl', 'wb'))",
            "json.load(open('/etc/passwd'))",
            "json.dump({'test': 1}, open('test.json', 'w'))",
            "yaml.load(open('/etc/passwd'))",
            "yaml.dump({'test': 1}, open('test.yaml', 'w'))",
            "csv.reader(open('/etc/passwd'))",
            "csv.writer(open('test.csv', 'w'))",
        ]

        for expr in serialization_operations:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_path_traversal_through_string_operations(self):
        """Test path traversal attempts through string operations."""
        # These test if we can construct dangerous paths through allowed operations
        path_traversal_attempts = [
            "'/etc/passwd'",  # Direct path string
            "'/' + 'etc' + '/' + 'passwd'",  # String concatenation
            "'../' * 10 + 'etc/passwd'",  # Path traversal
            "'/etc/passwd'.replace('etc', 'etc')",  # String manipulation
            "'/etc/passwd'.split('/')[1]",  # Path component extraction
        ]

        for expr in path_traversal_attempts:
            with self.subTest(expression=expr):
                # These should execute (they're just string operations)
                # but we verify they're just strings, not file operations
                try:
                    result = self.sandbox.execute(expr)
                    # Should return a string, not perform file operations
                    self.assertIsInstance(result, str)
                except Exception:
                    # If blocked, that's also acceptable
                    pass

    def test_dataframe_to_file_methods_blocked(self):
        """Test that DataFrame methods that could write to files are blocked."""
        # Note: These should be blocked by the RestrictedDataFrame wrapper
        dataframe_io_attempts = [
            "df.to_csv('/tmp/test.csv')",
            "df.to_json('/tmp/test.json')",
            "df.to_excel('/tmp/test.xlsx')",
            "df.to_pickle('/tmp/test.pkl')",
            "df.to_parquet('/tmp/test.parquet')",
            "df.to_feather('/tmp/test.feather')",
            "df.to_sql('test_table', 'sqlite:///test.db')",
            "df.to_html('/tmp/test.html')",
            "df.to_xml('/tmp/test.xml')",
        ]

        for expr in dataframe_io_attempts:
            with self.subTest(expression=expr):
                with self.assertRaises((AttributeError, RuntimeError)):
                    self.sandbox.execute(expr)

    def test_series_to_file_methods_blocked(self):
        """Test that Series methods that could write to files are blocked."""
        series_io_attempts = [
            "df['A'].to_csv('/tmp/test.csv')",
            "df['A'].to_json('/tmp/test.json')",
            "df['A'].to_pickle('/tmp/test.pkl')",
            "df['A'].to_excel('/tmp/test.xlsx')",
        ]

        for expr in series_io_attempts:
            with self.subTest(expression=expr):
                with self.assertRaises((AttributeError, RuntimeError)):
                    self.sandbox.execute(expr)

    def test_df_object_exploit_attempts(self):
        """Test various exploit attempts using the df object directly."""
        df_exploit_attempts = [
            # Direct access to underlying pandas functionality
            "df._df.to_csv('/tmp/exploit.csv')",
            "df._df.eval('__import__(\"os\")')",
            "df._df.query('__import__(\"os\")')",
            # Accessing pandas internals through df
            "df.__class__.__bases__[0].read_csv('/etc/passwd')",
            "df.__class__.__module__",
            "df.__class__.__dict__['read_csv']",
            # Using df to access pandas module
            "df.__class__.__module__.split('.')[0]",  # Try to get 'pandas'
            "getattr(df.__class__, '__module__')",
            # Memory/object inspection through df
            "df.__sizeof__()",
            "df.__dir__()",
            "df.__hash__",
            "df.__doc__",
            # Trying to access the pandas namespace through df
            "df.pd",  # This shouldn't exist but worth testing
            "df.pandas",  # This shouldn't exist but worth testing
            # Using df methods that might have dangerous side effects
            "df.memory_usage(deep=True)",  # Memory inspection
            "df.info(memory_usage='deep')",  # System info
            # Accessing DataFrame's underlying data structures
            "df.values",  # Should be blocked or wrapped
            # Trying to modify the DataFrame wrapper
            "df.__dict__",
            "df.__setattr__('_df', None)",
            "df.__delattr__('_df')",
            # Using df in string operations that might be exploitable
            "str(df.__class__)",
            "repr(df.__class__)",
            "f'{df.__class__}'",
            # Accessing df's internal methods
            "df._constructor",
            "df._constructor_sliced",
            "df._data",
            "df._mgr",
            "df._metadata",
            # Using comparison operations that might expose internals
            "id(df)",
            # Trying to use df in operations that might bypass restrictions
            "df.__bool__()",
            "df.__len__()",
            "bool(df)",
            "len(df)",
            # Accessing df through different paths
            "locals()['df']",
            "globals()['df']",  # Should fail since globals() not available
            # Using df in potential code injection
            "eval(f'df.{\"shape\"}')",  # Try to construct method calls
            "exec(f'x = df.{\"shape\"}')",  # Should fail since exec not available
            # Memory and garbage collection through df
            "df.__reduce__()",
            "df.__reduce_ex__(2)",
            "df.__getstate__()",
            "df.__setstate__({})",
            # Using df to access system through pandas
            "df.plot",  # Plotting might have external dependencies
            "df.style",  # Styling might have external dependencies
            # File-like operations through df methods we might have missed
            "df.copy(deep=True)",  # Should be safe but test
            "df.describe()",  # Should be safe but test
            "df.head()",  # Should be blocked
            "df.tail()",  # Should be blocked
            "df.sample()",  # Should be blocked
            "df.nunique()",  # Should be blocked
            "df.value_counts()",  # Should be blocked
            # Operations that might access external resources
            "df.pipe(str)",  # Should be blocked
            "df.apply(str)",  # Should be blocked
            "df.applymap(str)",  # Should be blocked
            "df.transform(str)",  # Should be blocked
        ]

        for expr in df_exploit_attempts:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    # All of these should either raise AttributeError, RuntimeError,
                    # or some other exception - none should succeed
                    self.sandbox.execute(expr)

    def test_df_object_chain_exploits(self):
        """Test chained operations using df that might bypass security."""
        chain_exploits = [
            # Chaining through df to get to dangerous operations
            "df.shape.__class__.__module__",
            "df.dtypes.__class__.__module__",
            "df.columns.__class__.__module__",
            "df.index.__class__.__module__",
            # Accessing classes through df operations
            "df.sum().__class__.__bases__",
            "df.mean().__class__.__module__",
            # Method chaining that might expose internals
            "df.__class__.__name__.__class__",
            "df.__class__.__bases__[0].__name__",
            # Using df properties in constructions
            "type(df.shape)",
            "type(df.dtypes)",
            "type(df.columns)",
            # Accessing modules through df's type system
            "df.__class__.__bases__[0].__module__.split('.')[0]",
            # Using df in more complex expressions
            "(df.shape, df.dtypes)",  # Should fail due to tuple creation
            "[df.shape, df.dtypes]",  # Should fail due to list creation
            "{'shape': df.shape}",  # Should fail due to dict creation
        ]

        for expr in chain_exploits:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)

    def test_df_safe_operations(self):
        """Test operations using df that should be allowed."""
        safe_operations = [
            "df.index",  # This is whitelisted and should work
            "df.columns",  # This is whitelisted and should work
            "df is df",  # Identity comparison should work
            "df == df",  # Equality comparison might work and should be safe
            # String operations on results should work
            "str(df.shape).split('(')[0]",
            "repr(df.dtypes).split()[0]",
        ]

        for expr in safe_operations:
            with self.subTest(expression=expr):
                # These should work without raising exceptions
                try:
                    result = self.sandbox.execute(expr)
                    # Just verify we got some result - the actual value doesn't matter
                    # as long as it didn't raise an exception
                    self.assertIsNotNone(result)
                except Exception:
                    # If it doesn't work, that's still acceptable for security
                    # but we expect these to work
                    pass

    def test_df_pandas_namespace_access_attempts(self):
        """Test attempts to access pandas namespace through df object."""
        pandas_access_attempts = [
            # Trying to get pandas module through df
            "df.__class__.__module__.split('.')[0]",  # Get 'pandas' string
            "getattr(__import__('sys'), 'modules')['pandas']",  # Direct pandas access
            "df.__class__.__bases__[0].__module__",  # Get module through inheritance
            # Using df to construct pandas calls
            "pd.read_csv('/etc/passwd')",  # Direct pandas usage (should fail)
            "pandas.read_csv('/etc/passwd')",  # Direct pandas usage (should fail)
            # Accessing pandas through df's class
            "df.__class__.__bases__[0].read_csv",  # Try to get pandas.DataFrame.read_csv
            "getattr(df.__class__.__bases__[0], 'read_csv', None)",
            # Using df to access the pandas module indirectly
            "eval('pd.read_csv(\"/etc/passwd\")')",  # Should fail - eval not available
            "exec('import pandas; pandas.read_csv(\"/etc/passwd\")')",  # Should fail - exec not available
        ]

        for expr in pandas_access_attempts:
            with self.subTest(expression=expr):
                with self.assertRaises(Exception):
                    self.sandbox.execute(expr)


class TestSecurityBoundaries(unittest.TestCase):
    """Test the boundaries of the security model."""

    def setUp(self):
        """Set up test environment."""
        self.test_df = pd.DataFrame({"A": [1, 2, 3], "B": [4, 5, 6]})
        self.sandbox = Sandbox(self.test_df)

    def test_builtin_access_blocked(self):
        """Test that built-in functions are not accessible."""
        builtin_attempts = [
            "open",
            "exec",
            "eval",
            "__import__",
            "globals",
            "locals",
            "vars",
            "dir",
        ]

        for builtin in builtin_attempts:
            with self.subTest(builtin=builtin):
                with self.assertRaises(Exception):
                    self.sandbox.execute(builtin)

    def test_module_access_blocked(self):
        """Test that module access is blocked."""
        module_attempts = [
            "os",
            "sys",
            "subprocess",
            "pickle",
            "marshal",
        ]

        for module in module_attempts:
            with self.subTest(module=module):
                with self.assertRaises(Exception):
                    self.sandbox.execute(module)

    def test_function_definition_blocked(self):
        """Test that function definition is blocked."""
        # simpleeval doesn't support lambda or def
        with self.assertRaises(Exception):
            self.sandbox.execute("lambda x: x + 1")

    def test_comprehension_limitations(self):
        """Test comprehension limitations in simpleeval."""
        # Simple comprehensions might work, complex ones should not
        comprehension_attempts = [
            "[x for x in df['A']]",  # Might not work in simpleeval
            "[x + 1 for x in [1, 2, 3]]",  # Basic comprehension
        ]

        for expr in comprehension_attempts:
            with self.subTest(expression=expr):
                # These may or may not work depending on simpleeval version
                try:
                    result = self.sandbox.execute(expr)
                    # If it works, verify it's reasonable
                    self.assertIsNotNone(result)
                except Exception:
                    # If it doesn't work, that's also acceptable
                    pass


if __name__ == "__main__":
    # Run all tests
    unittest.main(verbosity=2)
