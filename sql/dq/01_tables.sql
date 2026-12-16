/*
    erp_dq: data quality (02-data-model.md § 5). EDW's columns, plus Amount on quarantined rows so the
    amount reconciliation and the payroll tie-out can count money that was held back. Safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
IF OBJECT_ID(N'erp_dq.[Rule]', N'U') IS NULL
    CREATE TABLE erp_dq.[Rule] (
        RuleCode     varchar(40)   NOT NULL CONSTRAINT pk_erp_Rule PRIMARY KEY,
        Entity       varchar(30)   NOT NULL,
        RuleType     varchar(20)   NOT NULL CONSTRAINT ck_erp_Rule_RuleType CHECK (RuleType IN ('Completeness', 'Validity', 'Uniqueness', 'Referential', 'Timeliness')),
        Severity     varchar(20)   NOT NULL CONSTRAINT ck_erp_Rule_Severity CHECK (Severity IN ('Reject', 'Flag', 'UnknownMember')),
        Precedence   int           NOT NULL,
        Description  nvarchar(400) NOT NULL,
        IsActive     bit           NOT NULL CONSTRAINT df_erp_Rule_IsActive DEFAULT (1)
    );
GO
IF OBJECT_ID(N'erp_dq.RuleResult', N'U') IS NULL
    CREATE TABLE erp_dq.RuleResult (
        RuleResultID  int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_RuleResult PRIMARY KEY,
        BatchID       int          NOT NULL,
        RuleCode      varchar(40)  NOT NULL CONSTRAINT fk_erp_RuleResult_Rule REFERENCES erp_dq.[Rule] (RuleCode),
        RowsChecked   int          NOT NULL,
        RowsFailed    int          NOT NULL,
        RunAt         datetime2(3) NOT NULL CONSTRAINT df_erp_RuleResult_RunAt DEFAULT (SYSUTCDATETIME())
    );
GO
IF OBJECT_ID(N'erp_dq.Quarantine', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dq.Quarantine (
        QuarantineID     bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_Quarantine PRIMARY KEY,
        BatchID          int            NOT NULL,
        Entity           varchar(30)    NOT NULL,
        RawRowID         bigint         NOT NULL,
        SourceId         varchar(20)    NULL,      -- the resource's source Id (ERP-DEC-16)
        RecordKey        nvarchar(200)  NULL,
        RecordDate       date           NULL,      -- the record's own date, for the orphan grace period
        RuleCode         varchar(40)    NOT NULL CONSTRAINT fk_erp_Quarantine_Rule REFERENCES erp_dq.[Rule] (RuleCode),
        Reason           nvarchar(400)  NOT NULL,
        Disposition      varchar(20)    NOT NULL CONSTRAINT ck_erp_Quarantine_Disposition CHECK (Disposition IN ('Rejected', 'LoadedAsUnknown', 'Resolved', 'Orphan')),
        Amount           decimal(14,2)  NULL,
        PayloadJson      nvarchar(max)  NULL,
        QuarantinedAt    datetime2(3)   NOT NULL CONSTRAINT df_erp_Quarantine_QuarantinedAt DEFAULT (SYSUTCDATETIME()),
        ResolvedBatchID  int            NULL
    );
    CREATE INDEX ix_erp_Quarantine_Batch_Entity ON erp_dq.Quarantine (BatchID, Entity) INCLUDE (RuleCode, Disposition, RawRowID, Amount);
END;
GO
