/*
    erp_etl: run control (02-data-model.md § 4). EDW's design in this project's own schema (D5), plus
    EdwBatchID, the page manifest, money in reconciliation, and business checks. Safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
IF OBJECT_ID(N'erp_etl.Step', N'U') IS NULL
    CREATE TABLE erp_etl.Step (
        StepName      varchar(60)  NOT NULL CONSTRAINT pk_erp_Step PRIMARY KEY,
        StepOrder     int          NOT NULL CONSTRAINT uq_erp_Step_StepOrder UNIQUE,
        StepType      varchar(10)  NOT NULL CONSTRAINT ck_erp_Step_StepType CHECK (StepType IN ('Python', 'Proc', 'SSIS')),
        TargetObject  varchar(128) NULL,
        IsEnabled     bit          NOT NULL CONSTRAINT df_erp_Step_IsEnabled DEFAULT (1)
    );
GO
IF OBJECT_ID(N'erp_etl.BatchRun', N'U') IS NULL
    CREATE TABLE erp_etl.BatchRun (
        BatchID       int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_BatchRun PRIMARY KEY,
        BatchType     varchar(12)   NOT NULL CONSTRAINT ck_erp_BatchRun_BatchType CHECK (BatchType IN ('Full', 'Incremental')),
        AsOfDate      date          NOT NULL,
        Orchestrator  varchar(20)   NOT NULL CONSTRAINT ck_erp_BatchRun_Orchestrator CHECK (Orchestrator IN ('PythonRunner', 'SSIS')),
        Status        varchar(10)   NOT NULL CONSTRAINT ck_erp_BatchRun_Status CHECK (Status IN ('Running', 'Succeeded', 'Failed')),
        EdwBatchID    int           NOT NULL,   -- the EDW batch this one ran against (ERP-DEC-07)
        StartedAt     datetime2(3)  NOT NULL CONSTRAINT df_erp_BatchRun_StartedAt DEFAULT (SYSUTCDATETIME()),
        EndedAt       datetime2(3)  NULL,
        ResumeCount   int           NOT NULL CONSTRAINT df_erp_BatchRun_ResumeCount DEFAULT (0),
        ErrorMessage  nvarchar(2000) NULL
    );
GO
IF OBJECT_ID(N'erp_etl.StepRun', N'U') IS NULL
BEGIN
    CREATE TABLE erp_etl.StepRun (
        StepRunID     int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_StepRun PRIMARY KEY,
        BatchID       int           NOT NULL CONSTRAINT fk_erp_StepRun_BatchRun REFERENCES erp_etl.BatchRun (BatchID),
        StepName      varchar(60)   NOT NULL CONSTRAINT fk_erp_StepRun_Step REFERENCES erp_etl.Step (StepName),
        Attempt       int           NOT NULL,
        StepOrder     int           NOT NULL,
        Status        varchar(10)   NOT NULL CONSTRAINT ck_erp_StepRun_Status CHECK (Status IN ('Running', 'Succeeded', 'Failed', 'Skipped')),
        StartedAt     datetime2(3)  NOT NULL CONSTRAINT df_erp_StepRun_StartedAt DEFAULT (SYSUTCDATETIME()),
        EndedAt       datetime2(3)  NULL,
        RowsIn        int NULL, RowsOut int NULL, RowsRejected int NULL,
        ErrorMessage  nvarchar(2000) NULL,
        CONSTRAINT uq_erp_StepRun_Batch_Step_Attempt UNIQUE (BatchID, StepName, Attempt)
    );
END;
GO
IF OBJECT_ID(N'erp_etl.Watermark', N'U') IS NULL
    CREATE TABLE erp_etl.Watermark (
        SourceName      varchar(40)  NOT NULL CONSTRAINT pk_erp_Watermark PRIMARY KEY,   -- API resource name
        WatermarkValue  datetime2(3) NOT NULL,
        PreviousValue   datetime2(3) NULL,                                                -- EDW DEC-27
        UpdatedBatchID  int          NOT NULL,
        UpdatedAt       datetime2(3) NOT NULL CONSTRAINT df_erp_Watermark_UpdatedAt DEFAULT (SYSUTCDATETIME())
    );
GO
IF OBJECT_ID(N'erp_etl.PageManifest', N'U') IS NULL
    CREATE TABLE erp_etl.PageManifest (
        PageID         int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_PageManifest PRIMARY KEY,
        BatchID        int           NOT NULL,
        Resource       varchar(40)   NOT NULL,
        WindowFrom     datetime2(3)  NOT NULL,
        WindowTo       datetime2(3)  NOT NULL,
        PageOffset     int           NOT NULL,
        PageLimit      int           NOT NULL,
        ItemCount      int           NOT NULL,
        HasMore        bit           NOT NULL,
        TotalResults   int           NOT NULL,
        PayloadSHA256  char(64)      NOT NULL,
        ReceivedAt     datetime2(3)  NOT NULL CONSTRAINT df_erp_PageManifest_ReceivedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT uq_erp_PageManifest_Batch_Page UNIQUE (BatchID, Resource, WindowTo, PageOffset)
    );
GO
IF OBJECT_ID(N'erp_etl.Reconciliation', N'U') IS NULL
    CREATE TABLE erp_etl.Reconciliation (
        ReconID           int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_Reconciliation PRIMARY KEY,
        BatchID           int            NOT NULL,
        Entity            varchar(30)    NOT NULL,
        SourceRows        int            NOT NULL,
        RawRows           int            NOT NULL,
        StgRows           int            NOT NULL,
        QuarantinedRows   int            NOT NULL,
        DuplicateRows     int            NOT NULL,
        DwRows            int            NULL,
        ExpectedDwRows    int            NULL,
        RawAmount         decimal(16,2)  NULL,
        StgAmount         decimal(16,2)  NULL,
        QuarantinedAmount decimal(16,2)  NULL,
        DwAmount          decimal(16,2)  NULL,
        ExpectedDwAmount  decimal(16,2)  NULL,
        Status            varchar(4)     NOT NULL CONSTRAINT ck_erp_Reconciliation_Status CHECK (Status IN ('Pass', 'Fail')),
        CheckedAt         datetime2(3)   NOT NULL CONSTRAINT df_erp_Reconciliation_CheckedAt DEFAULT (SYSUTCDATETIME())
    );
GO
IF OBJECT_ID(N'erp_etl.BusinessCheck', N'U') IS NULL
    CREATE TABLE erp_etl.BusinessCheck (
        CheckID          int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_BusinessCheck PRIMARY KEY,
        BatchID          int            NOT NULL,
        CheckCode        varchar(20)    NOT NULL CONSTRAINT ck_erp_BusinessCheck_Code CHECK (CheckCode IN ('JOURNAL_BALANCE', 'PAYROLL_GL_TIE')),
        ScopeKey         varchar(60)    NOT NULL,
        ExpectedAmount   decimal(16,2)  NULL,
        ActualAmount     decimal(16,2)  NULL,
        QuarantinedAmount decimal(16,2) NULL,
        Difference       decimal(16,2)  NULL,
        Status           varchar(10)    NOT NULL CONSTRAINT ck_erp_BusinessCheck_Status CHECK (Status IN ('Pass', 'Explained', 'Fail')),
        CheckedAt        datetime2(3)   NOT NULL CONSTRAINT df_erp_BusinessCheck_CheckedAt DEFAULT (SYSUTCDATETIME())
    );
GO
IF OBJECT_ID(N'erp_etl.PackageEventLog', N'U') IS NULL
    CREATE TABLE erp_etl.PackageEventLog (
        EventID      int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_PackageEventLog PRIMARY KEY,
        BatchID      int            NULL,
        PackageName  nvarchar(200)  NOT NULL,
        TaskName     nvarchar(200)  NULL,
        EventType    varchar(20)    NOT NULL CONSTRAINT ck_erp_PackageEventLog_EventType CHECK (EventType IN ('OnPreExecute', 'OnPostExecute', 'OnError', 'OnWarning')),
        Message      nvarchar(4000) NULL,
        EventTime    datetime2(3)   NOT NULL CONSTRAINT df_erp_PackageEventLog_EventTime DEFAULT (SYSUTCDATETIME())
    );
GO
