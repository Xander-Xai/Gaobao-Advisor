"""The Java-owned import tables are part of the project schema contract."""

from db.schema_contract import ADMISSION_IMPORT_TABLES, ALL_TABLES
from tests.mysql_guard import project_tables


def test_java_import_tables_are_registered_as_project_tables():
    expected = {
        "admission_import_batches",
        "admission_import_records",
        "admission_import_requests",
        "admission_publish_log",
    }
    assert expected == set(ADMISSION_IMPORT_TABLES)
    assert expected <= set(ALL_TABLES)
    assert expected <= project_tables()


def test_java_import_tables_are_existence_checked_without_python_models():
    from db.database import Base

    # No Python ORM model is required for Java-owned tables; the guard must
    # still accept them without demanding a model definition.
    assert not (set(ADMISSION_IMPORT_TABLES) & set(Base.metadata.tables))
