/*
    Adds the five erp_* schemas to EDW's database (D4, ERP-DEC-01). Runs as sa. Safe to run more than once.
    EduDW must already exist and be loaded by EDW: this project never creates or alters EDW's database.
*/
IF DB_ID(N'$(EDW_DB_NAME)') IS NULL
    THROW 50100, N'Database $(EDW_DB_NAME) does not exist. Load EDW first (EDW: make rebuild).', 1;
GO
USE [$(EDW_DB_NAME)];
GO
IF OBJECT_ID(N'dw.DimSchool', N'U') IS NULL OR OBJECT_ID(N'etl.BatchRun', N'U') IS NULL
    THROW 50101, N'$(EDW_DB_NAME) has no EDW warehouse (dw.DimSchool, etl.BatchRun). Load EDW first.', 1;
GO
IF SCHEMA_ID(N'erp_raw') IS NULL EXEC (N'CREATE SCHEMA erp_raw AUTHORIZATION dbo;');
IF SCHEMA_ID(N'erp_stg') IS NULL EXEC (N'CREATE SCHEMA erp_stg AUTHORIZATION dbo;');
IF SCHEMA_ID(N'erp_dw')  IS NULL EXEC (N'CREATE SCHEMA erp_dw AUTHORIZATION dbo;');
IF SCHEMA_ID(N'erp_etl') IS NULL EXEC (N'CREATE SCHEMA erp_etl AUTHORIZATION dbo;');
IF SCHEMA_ID(N'erp_dq')  IS NULL EXEC (N'CREATE SCHEMA erp_dq AUTHORIZATION dbo;');
GO
