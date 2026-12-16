/*
    Two least-privilege logins (ERP-DEC-10). Runs as sa. Safe to run more than once: an existing login gets
    its password reset to the value in .env.
      erp_etl     reads and writes the five erp_* schemas and runs their procs; reads only the EDW objects it
                  needs (dw.DimDate, dw.DimSchool, dw.DimTeacher, etl.BatchRun). It can't change any schema.
      erp_report  reads erp_dw and the two shared dimensions. It can't see erp_raw or erp_stg, which hold
                  names and individual pay (ERP-DEC-04).
    These GRANTs change permissions on EDW objects, not EDW's schema; EDW's freeze doesn't cover permissions.
*/
USE master;
GO
IF SUSER_ID(N'erp_etl') IS NULL
    CREATE LOGIN erp_etl WITH PASSWORD = N'$(ERP_ETL_LOGIN_PASSWORD)', CHECK_POLICY = ON, DEFAULT_DATABASE = [$(EDW_DB_NAME)];
ELSE
    ALTER LOGIN erp_etl WITH PASSWORD = N'$(ERP_ETL_LOGIN_PASSWORD)';
IF SUSER_ID(N'erp_report') IS NULL
    CREATE LOGIN erp_report WITH PASSWORD = N'$(ERP_REPORT_LOGIN_PASSWORD)', CHECK_POLICY = ON, DEFAULT_DATABASE = [$(EDW_DB_NAME)];
ELSE
    ALTER LOGIN erp_report WITH PASSWORD = N'$(ERP_REPORT_LOGIN_PASSWORD)';
GO
USE [$(EDW_DB_NAME)];
GO
IF USER_ID(N'erp_etl') IS NULL CREATE USER erp_etl FOR LOGIN erp_etl WITH DEFAULT_SCHEMA = erp_etl;
IF USER_ID(N'erp_report') IS NULL CREATE USER erp_report FOR LOGIN erp_report WITH DEFAULT_SCHEMA = erp_dw;
GO
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::erp_raw TO erp_etl;
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::erp_stg TO erp_etl;
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::erp_dw  TO erp_etl;
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::erp_etl TO erp_etl;
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON SCHEMA::erp_dq  TO erp_etl;
GRANT SELECT ON dw.DimDate TO erp_etl;
GRANT SELECT ON dw.DimSchool TO erp_etl;
GRANT SELECT ON dw.DimTeacher TO erp_etl;
GRANT SELECT ON etl.BatchRun TO erp_etl;
GRANT SELECT ON SCHEMA::erp_dw TO erp_report;
GRANT SELECT ON dw.DimDate TO erp_report;
GRANT SELECT ON dw.DimSchool TO erp_report;
GO
