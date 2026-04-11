"""
Tag lookup tools for querying tag metadata from the tags table.

These tools enforce the CRITICAL workflow of looking up tag information separately
before querying telemetry tables, preventing JOIN operations.
"""

import json
import logging
from typing import Optional
from sqlalchemy import text

from src.app_config.environment import TAG_MAPPING_CONFIG_PATH
from src.utilities.config_loader import load_json_config
from .database_tools import DatabaseManager

logger = logging.getLogger(__name__)


class TagLookupTools:
    """Tools for looking up tag information from the tags table."""

    def __init__(self, database_manager: DatabaseManager):
        self.db_manager = database_manager

    async def lookup_tag_by_human_name(self, human_name: str) -> str:
        """
        Look up tag information by humanName from the tag_mapping_config.json mappings.

        This function:
        1. Searches the mapping file for the provided humanName
        2. Extracts the tagId from the mapping
        3. Queries the tags table for id, data_type, name, and units
        4. Returns tag metadata needed for telemetry queries

        Args:
            human_name: The human-readable sensor name (e.g., 'Feed water pH', 'Backwash flow')

        Returns:
            JSON string containing tag_id, data_type, name, units, or error message
        """
        try:
            # First, load the mapping file to get the tagId (local or S3)
            # Note: In production, this should be cached or loaded once at initialization
            mapping_file_path = TAG_MAPPING_CONFIG_PATH

            try:
                mapping_data = load_json_config(mapping_file_path)
            except FileNotFoundError:
                return json.dumps({
                    "success": False,
                    "error": f"Mapping file not found: {mapping_file_path}",
                    "human_name": human_name
                })

            # Find the matching entry by humanName (case-insensitive)
            tag_id = None
            human_name_lower = human_name.lower()

            for entry in mapping_data:
                if entry.get("humanName", "").lower() == human_name_lower:
                    tag_id = entry.get("tagId")
                    break

            if tag_id is None:
                return json.dumps({
                    "success": False,
                    "error": f"No tag found for humanName: {human_name}",
                    "human_name": human_name,
                    "suggestion": "Try using lookup_tag_by_tag_path if you have the tagPath instead"
                })

            # Now query the tags table for the tag information
            session_maker = self.db_manager.get_primary_session_maker()

            async with session_maker() as session:
                query = """
                SELECT id, data_type, name, units, description
                FROM tags
                WHERE id = :tag_id AND deleted_at IS NULL
                """

                result = await session.execute(text(query), {"tag_id": tag_id})
                row = result.fetchone()

                if not row:
                    return json.dumps({
                        "success": False,
                        "error": f"Tag with id={tag_id} not found in tags table or has been deleted",
                        "tag_id": tag_id,
                        "human_name": human_name
                    })

                # Return the tag information
                return json.dumps({
                    "success": True,
                    "tag_id": row[0],
                    "data_type": row[1],
                    "name": row[2],
                    "units": row[3],
                    "description": row[4],
                    "human_name": human_name,
                    "telemetry_table_mapping": self._get_telemetry_table_name(row[1])
                }, indent=2)

        except Exception as e:
            logger.error(f"Error looking up tag by human name '{human_name}': {e}")
            return json.dumps({
                "success": False,
                "error": str(e),
                "human_name": human_name
            })

    async def lookup_tag_by_tag_path(self, tag_path: str) -> str:
        """
        Look up tag information by tagPath from the tag_mapping_config.json mappings.

        This function:
        1. Searches the mapping file for the provided tagPath
        2. Extracts the tagId from the mapping
        3. Queries the tags table for id, data_type, name, and units
        4. Returns tag metadata needed for telemetry queries

        Args:
            tag_path: The tag path (e.g., 'MCP_PLC/AI/RAW_PH', 'MCP_PLC/GENERAL/TOTAL_RAW_FLOW')

        Returns:
            JSON string containing tag_id, data_type, name, units, or error message
        """
        try:
            # First, load the mapping file to get the tagId (local or S3)
            mapping_file_path = TAG_MAPPING_CONFIG_PATH

            try:
                mapping_data = load_json_config(mapping_file_path)
            except FileNotFoundError:
                return json.dumps({
                    "success": False,
                    "error": f"Mapping file not found: {mapping_file_path}",
                    "tag_path": tag_path
                })

            # Find the matching entry by tagPath
            tag_id = None

            for entry in mapping_data:
                if entry.get("tagPath") == tag_path:
                    tag_id = entry.get("tagId")
                    break

            if tag_id is None:
                return json.dumps({
                    "success": False,
                    "error": f"No tag found for tagPath: {tag_path}",
                    "tag_path": tag_path,
                    "suggestion": "Try using lookup_tag_by_human_name if you have the humanName instead"
                })

            # Now query the tags table for the tag information
            session_maker = self.db_manager.get_primary_session_maker()

            async with session_maker() as session:
                query = """
                SELECT id, data_type, name, units, description
                FROM tags
                WHERE id = :tag_id AND deleted_at IS NULL
                """

                result = await session.execute(text(query), {"tag_id": tag_id})
                row = result.fetchone()

                if not row:
                    return json.dumps({
                        "success": False,
                        "error": f"Tag with id={tag_id} not found in tags table or has been deleted",
                        "tag_id": tag_id,
                        "tag_path": tag_path
                    })

                # Return the tag information
                return json.dumps({
                    "success": True,
                    "tag_id": row[0],
                    "data_type": row[1],
                    "name": row[2],
                    "units": row[3],
                    "description": row[4],
                    "tag_path": tag_path,
                    "telemetry_table_mapping": self._get_telemetry_table_name(row[1])
                }, indent=2)

        except Exception as e:
            logger.error(f"Error looking up tag by tag path '{tag_path}': {e}")
            return json.dumps({
                "success": False,
                "error": str(e),
                "tag_path": tag_path
            })

    async def lookup_tag_by_id(self, tag_id: int) -> str:
        """
        Look up tag information directly by tag ID from the tags table.

        This function:
        1. Queries the tags table for id, data_type, name, and units
        2. Returns tag metadata needed for telemetry queries

        Args:
            tag_id: The tag ID

        Returns:
            JSON string containing tag_id, data_type, name, units, or error message
        """
        try:
            session_maker = self.db_manager.get_primary_session_maker()

            async with session_maker() as session:
                query = """
                SELECT id, data_type, name, units, description
                FROM tags
                WHERE id = :tag_id AND deleted_at IS NULL
                """

                result = await session.execute(text(query), {"tag_id": tag_id})
                row = result.fetchone()

                if not row:
                    return json.dumps({
                        "success": False,
                        "error": f"Tag with id={tag_id} not found in tags table or has been deleted",
                        "tag_id": tag_id
                    })

                # Return the tag information
                return json.dumps({
                    "success": True,
                    "tag_id": row[0],
                    "data_type": row[1],
                    "name": row[2],
                    "units": row[3],
                    "description": row[4],
                    "telemetry_table_mapping": self._get_telemetry_table_name(row[1])
                }, indent=2)

        except Exception as e:
            logger.error(f"Error looking up tag by id '{tag_id}': {e}")
            return json.dumps({
                "success": False,
                "error": str(e),
                "tag_id": tag_id
            })

    def _get_telemetry_table_name(self, data_type: str) -> str:
        """
        Map data_type to the corresponding telemetry table name.

        Args:
            data_type: The data type from the tags table

        Returns:
            The name of the telemetry table to query
        """
        # Mapping from data_type to telemetry table name
        data_type_lower = data_type.lower()

        if data_type_lower == 'float':
            return 'tags_telemetry_floats'
        elif data_type_lower in ['double', 'double precision']:
            return 'tags_telemetry_doubles'
        elif data_type_lower in ['int', 'integer']:
            return 'tags_telemetry_ints'
        elif data_type_lower in ['bigint', 'int64']:
            return 'tags_telemetry_big_ints'
        elif data_type_lower in ['boolean', 'bool']:
            return 'tags_telemetry_booleans'
        elif data_type_lower in ['string', 'varchar']:
            return 'tags_telemetry_strings'
        elif data_type_lower in ['datetime', 'timestamp']:
            return 'tags_telemetry_datetimes'
        elif data_type_lower in ['bytea', 'bytestring']:
            return 'tags_telemetry_bytestrings'
        else:
            logger.warning(f"Unknown data_type: {data_type}, defaulting to tags_telemetry_floats")
            return 'tags_telemetry_floats'


def create_tag_lookup_tool_functions(database_manager: DatabaseManager):
    """
    Create tag lookup tool functions that can be used as DSPy tools.

    Returns a tuple of (TagLookupTools instance, dict of tool functions).
    The instance can be used directly from async contexts with await.
    The dict contains synchronous wrappers for non-async contexts.
    """
    tag_tools = TagLookupTools(database_manager)

    # Create wrapper functions that are synchronous (DSPy tools need sync functions)
    # We'll use asyncio to run the async functions properly
    import asyncio

    def lookup_tag_by_human_name(human_name: str) -> str:
        """Look up tag information by human-readable sensor name (e.g., 'Feed water pH', 'Backwash flow').

        This tool searches the tag_mapping_config.json file and tags table to find:
        - tag_id: The ID to use in WHERE clauses
        - data_type: The data type (float, double, int, etc.)
        - telemetry_table_mapping: The exact telemetry table to query
        - name, units, description: Metadata for presenting results

        Returns JSON string with tag information or error message.
        """
        try:
            # Try to get the running loop, or create a new one if needed
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(tag_tools.lookup_tag_by_human_name(human_name))
                loop.close()
                return result
            else:
                # If we're already in an async context, create a task
                return asyncio.run_coroutine_threadsafe(
                    tag_tools.lookup_tag_by_human_name(human_name), loop
                ).result()
        except Exception as e:
            logger.error(f"Error in lookup_tag_by_human_name wrapper: {e}")
            return json.dumps({"success": False, "error": str(e), "human_name": human_name})

    def lookup_tag_by_tag_path(tag_path: str) -> str:
        """Look up tag information by tag path (e.g., 'MCP_PLC/AI/RAW_PH').

        This tool searches the tag_mapping_config.json file and tags table to find:
        - tag_id: The ID to use in WHERE clauses
        - data_type: The data type (float, double, int, etc.)
        - telemetry_table_mapping: The exact telemetry table to query
        - name, units, description: Metadata for presenting results

        Returns JSON string with tag information or error message.
        """
        try:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(tag_tools.lookup_tag_by_tag_path(tag_path))
                loop.close()
                return result
            else:
                return asyncio.run_coroutine_threadsafe(
                    tag_tools.lookup_tag_by_tag_path(tag_path), loop
                ).result()
        except Exception as e:
            logger.error(f"Error in lookup_tag_by_tag_path wrapper: {e}")
            return json.dumps({"success": False, "error": str(e), "tag_path": tag_path})

    def lookup_tag_by_id(tag_id: int) -> str:
        """Look up tag information by tag ID.

        This tool queries the tags table to find:
        - tag_id: The ID to use in WHERE clauses
        - data_type: The data type (float, double, int, etc.)
        - telemetry_table_mapping: The exact telemetry table to query
        - name, units, description: Metadata for presenting results

        Returns JSON string with tag information or error message.
        """
        try:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(tag_tools.lookup_tag_by_id(tag_id))
                loop.close()
                return result
            else:
                return asyncio.run_coroutine_threadsafe(
                    tag_tools.lookup_tag_by_id(tag_id), loop
                ).result()
        except Exception as e:
            logger.error(f"Error in lookup_tag_by_id wrapper: {e}")
            return json.dumps({"success": False, "error": str(e), "tag_id": tag_id})

    # Return both the instance (for async contexts) and the wrappers (for sync contexts)
    return tag_tools, {
        "lookup_tag_by_human_name": lookup_tag_by_human_name,
        "lookup_tag_by_tag_path": lookup_tag_by_tag_path,
        "lookup_tag_by_id": lookup_tag_by_id
    }
