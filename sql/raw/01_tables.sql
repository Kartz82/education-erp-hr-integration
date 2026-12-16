/*
    erp_raw: one table per API resource, exactly as received, all text (02-data-model.md § 1, EDW DEC-09).
    No constraints besides the primary key: raw must accept bad rows so they can be caught later.
    Every stg proc reads one batch at a time, hence ix_..._BatchID. Safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
IF OBJECT_ID(N'erp_raw.CostCenter', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.CostCenter (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_CostCenter PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_CostCenter_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [CostCenterId]           nvarchar(200)  NULL,
        [CostCenterCode]         nvarchar(200)  NULL,
        [CostCenterName]         nvarchar(200)  NULL,
        [CostCenterType]         nvarchar(200)  NULL,
        [SchoolID]               nvarchar(200)  NULL,
        [EnabledFlag]            nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_CostCenter_BatchID ON erp_raw.CostCenter (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.AccountCombination', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.AccountCombination (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_AccountCombination PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_AccountCombination_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [CodeCombinationId]      nvarchar(200)  NULL,
        [Fund]                   nvarchar(200)  NULL,
        [Function]               nvarchar(200)  NULL,
        [Object]                 nvarchar(200)  NULL,
        [CostCenterCode]         nvarchar(200)  NULL,
        [AccountType]            nvarchar(200)  NULL,
        [EnabledFlag]            nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_AccountCombination_BatchID ON erp_raw.AccountCombination (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.Supplier', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.Supplier (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_Supplier PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_Supplier_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [SupplierId]             nvarchar(200)  NULL,
        [SupplierNumber]         nvarchar(200)  NULL,
        [SupplierName]           nvarchar(200)  NULL,
        [SupplierType]           nvarchar(200)  NULL,
        [EnabledFlag]            nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_Supplier_BatchID ON erp_raw.Supplier (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.Position', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.Position (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_Position PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_Position_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [PositionId]             nvarchar(200)  NULL,
        [PositionCode]           nvarchar(200)  NULL,
        [JobCode]                nvarchar(200)  NULL,
        [JobTitle]               nvarchar(200)  NULL,
        [JobFamily]              nvarchar(200)  NULL,
        [CostCenterCode]         nvarchar(200)  NULL,
        [BudgetedFTE]            nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_Position_BatchID ON erp_raw.Position (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.Worker', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.Worker (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_Worker PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_Worker_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [PersonId]               nvarchar(200)  NULL,
        [PersonNumber]           nvarchar(200)  NULL,
        [FirstName]              nvarchar(200)  NULL,
        [LastName]               nvarchar(200)  NULL,
        [HireDate]               nvarchar(200)  NULL,
        [TerminationDate]        nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_Worker_BatchID ON erp_raw.Worker (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.WorkerExternalIdentifier', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.WorkerExternalIdentifier (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_WorkerExternalIdentifier PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_WorkerExternalIdentifier_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [ExternalIdentifierId]   nvarchar(200)  NULL,
        [PersonNumber]           nvarchar(200)  NULL,
        [IdentifierType]         nvarchar(200)  NULL,
        [IdentifierValue]        nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_WorkerExternalIdentifier_BatchID ON erp_raw.WorkerExternalIdentifier (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.Assignment', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.Assignment (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_Assignment PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_Assignment_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [AssignmentRecordId]     nvarchar(200)  NULL,
        [AssignmentNumber]       nvarchar(200)  NULL,
        [PersonNumber]           nvarchar(200)  NULL,
        [PositionCode]           nvarchar(200)  NULL,
        [CostCenterCode]         nvarchar(200)  NULL,
        [FTE]                    nvarchar(200)  NULL,
        [AssignmentStatus]       nvarchar(200)  NULL,
        [SalaryAmount]           nvarchar(200)  NULL,
        [EffectiveStartDate]     nvarchar(200)  NULL,
        [EffectiveEndDate]       nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_Assignment_BatchID ON erp_raw.Assignment (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.BudgetLine', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.BudgetLine (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_BudgetLine PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_BudgetLine_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [BudgetLineId]           nvarchar(200)  NULL,
        [FiscalYear]             nvarchar(200)  NULL,
        [PeriodName]             nvarchar(200)  NULL,
        [CodeCombinationId]      nvarchar(200)  NULL,
        [BudgetAmount]           nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_BudgetLine_BatchID ON erp_raw.BudgetLine (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.JournalLine', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.JournalLine (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_JournalLine PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_JournalLine_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [JeLineId]               nvarchar(200)  NULL,
        [JeHeaderId]             nvarchar(200)  NULL,
        [JournalSource]          nvarchar(200)  NULL,
        [AccountingDate]         nvarchar(200)  NULL,
        [PeriodName]             nvarchar(200)  NULL,
        [CodeCombinationId]      nvarchar(200)  NULL,
        [EnteredDr]              nvarchar(200)  NULL,
        [EnteredCr]              nvarchar(200)  NULL,
        [LineDescription]        nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_JournalLine_BatchID ON erp_raw.JournalLine (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.Invoice', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.Invoice (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_Invoice PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_Invoice_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [InvoiceId]              nvarchar(200)  NULL,
        [InvoiceNumber]          nvarchar(200)  NULL,
        [SupplierNumber]         nvarchar(200)  NULL,
        [InvoiceDate]            nvarchar(200)  NULL,
        [InvoiceAmount]          nvarchar(200)  NULL,
        [InvoiceType]            nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_Invoice_BatchID ON erp_raw.Invoice (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.InvoiceLine', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.InvoiceLine (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_InvoiceLine PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_InvoiceLine_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [InvoiceLineId]          nvarchar(200)  NULL,
        [InvoiceId]              nvarchar(200)  NULL,
        [LineNumber]             nvarchar(200)  NULL,
        [CodeCombinationId]      nvarchar(200)  NULL,
        [LineAmount]             nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_InvoiceLine_BatchID ON erp_raw.InvoiceLine (BatchID);
END;
GO
IF OBJECT_ID(N'erp_raw.PayrollResult', N'U') IS NULL
BEGIN
    CREATE TABLE erp_raw.PayrollResult (
        RawRowID                 bigint IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_raw_PayrollResult PRIMARY KEY,
        BatchID                  int            NOT NULL,
        SourceEndpoint           nvarchar(300)  NOT NULL,
        PageOffset               int            NOT NULL,
        PagePosition             int            NOT NULL,
        LoadedAt                 datetime2(3)   NOT NULL CONSTRAINT df_erp_raw_PayrollResult_LoadedAt DEFAULT (SYSUTCDATETIME()),
        [ResultId]               nvarchar(200)  NULL,
        [PersonNumber]           nvarchar(200)  NULL,
        [AssignmentNumber]       nvarchar(200)  NULL,
        [PayPeriodEndDate]       nvarchar(200)  NULL,
        [PaymentDate]            nvarchar(200)  NULL,
        [EarningType]            nvarchar(200)  NULL,
        [Amount]                 nvarchar(200)  NULL,
        [CodeCombinationId]      nvarchar(200)  NULL,
        [LastUpdateDate]         nvarchar(200)  NULL
    );
    CREATE INDEX ix_erp_raw_PayrollResult_BatchID ON erp_raw.PayrollResult (BatchID);
END;
GO
