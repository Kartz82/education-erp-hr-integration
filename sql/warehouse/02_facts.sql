/*
    erp_dw facts (02-data-model.md § 3.2). The natural ID stays in each primary key, so a row loaded with a
    -1 key stays unique and can be re-keyed (EDW DEC-10). Every *Key column has an enforced foreign key,
    including the ones into EDW's dw.DimDate and dw.DimSchool (D4). Safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
IF OBJECT_ID(N'erp_dw.FactBudget', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.FactBudget (
        CodeCombinationId varchar(20)   NOT NULL,
        PeriodDateKey     int           NOT NULL CONSTRAINT fk_erp_FactBudget_Date REFERENCES dw.DimDate (DateKey),
        AccountKey        int           NOT NULL CONSTRAINT fk_erp_FactBudget_Account REFERENCES erp_dw.DimAccount (AccountKey),
        CostCenterKey     int           NOT NULL CONSTRAINT fk_erp_FactBudget_CostCenter REFERENCES erp_dw.DimCostCenter (CostCenterKey),
        SchoolKey         int           NOT NULL CONSTRAINT fk_erp_FactBudget_School REFERENCES dw.DimSchool (SchoolKey),
        BudgetAmount      decimal(14,2) NOT NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL,
        CONSTRAINT pk_erp_FactBudget PRIMARY KEY (CodeCombinationId, PeriodDateKey)
    );
    CREATE INDEX ix_erp_FactBudget_Unresolved ON erp_dw.FactBudget (CodeCombinationId) WHERE AccountKey = -1;
END;
GO
IF OBJECT_ID(N'erp_dw.FactGLLine', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.FactGLLine (
        JeLineId          varchar(20)   NOT NULL CONSTRAINT pk_erp_FactGLLine PRIMARY KEY,
        AccountingDateKey int           NOT NULL CONSTRAINT fk_erp_FactGLLine_Date REFERENCES dw.DimDate (DateKey),
        AccountKey        int           NOT NULL CONSTRAINT fk_erp_FactGLLine_Account REFERENCES erp_dw.DimAccount (AccountKey),
        CostCenterKey     int           NOT NULL CONSTRAINT fk_erp_FactGLLine_CostCenter REFERENCES erp_dw.DimCostCenter (CostCenterKey),
        SchoolKey         int           NOT NULL CONSTRAINT fk_erp_FactGLLine_School REFERENCES dw.DimSchool (SchoolKey),
        CodeCombinationId varchar(20)   NOT NULL,
        JeHeaderId        varchar(10)   NOT NULL,
        JournalSource     varchar(10)   NOT NULL,
        DebitAmount       decimal(14,2) NOT NULL,
        CreditAmount      decimal(14,2) NOT NULL,
        NetAmount         decimal(14,2) NOT NULL,      -- debit - credit
        IsLateAdjustment  bit           NOT NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL
    );
    -- Budget against actual by school and month, the main finance query.
    CREATE INDEX ix_erp_FactGLLine_SchoolKey_Date ON erp_dw.FactGLLine (SchoolKey, AccountingDateKey) INCLUDE (AccountKey, NetAmount);
    -- The journal-balance check reads one header at a time.
    CREATE INDEX ix_erp_FactGLLine_JeHeaderId ON erp_dw.FactGLLine (JeHeaderId) INCLUDE (DebitAmount, CreditAmount);
    CREATE INDEX ix_erp_FactGLLine_Unresolved ON erp_dw.FactGLLine (CodeCombinationId) WHERE AccountKey = -1;
END;
GO
IF OBJECT_ID(N'erp_dw.FactInvoiceLine', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.FactInvoiceLine (
        InvoiceId         varchar(20)   NOT NULL,
        LineNumber        int           NOT NULL,
        InvoiceDateKey    int           NOT NULL CONSTRAINT fk_erp_FactInvoiceLine_Date REFERENCES dw.DimDate (DateKey),
        SupplierKey       int           NOT NULL CONSTRAINT fk_erp_FactInvoiceLine_Supplier REFERENCES erp_dw.DimSupplier (SupplierKey),
        AccountKey        int           NOT NULL CONSTRAINT fk_erp_FactInvoiceLine_Account REFERENCES erp_dw.DimAccount (AccountKey),
        CostCenterKey     int           NOT NULL CONSTRAINT fk_erp_FactInvoiceLine_CostCenter REFERENCES erp_dw.DimCostCenter (CostCenterKey),
        SchoolKey         int           NOT NULL CONSTRAINT fk_erp_FactInvoiceLine_School REFERENCES dw.DimSchool (SchoolKey),
        CodeCombinationId varchar(20)   NOT NULL,
        SupplierNumber    varchar(10)   NOT NULL,
        InvoiceNumber     varchar(12)   NOT NULL,
        InvoiceType       varchar(12)   NOT NULL,
        LineAmount        decimal(14,2) NOT NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL,
        CONSTRAINT pk_erp_FactInvoiceLine PRIMARY KEY (InvoiceId, LineNumber)
    );
    CREATE INDEX ix_erp_FactInvoiceLine_UnresolvedSupplier ON erp_dw.FactInvoiceLine (SupplierNumber) WHERE SupplierKey = -1;
    CREATE INDEX ix_erp_FactInvoiceLine_UnresolvedAccount ON erp_dw.FactInvoiceLine (CodeCombinationId) WHERE AccountKey = -1;
END;
GO
IF OBJECT_ID(N'erp_dw.FactPayroll', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.FactPayroll (                -- summed: no worker, no individual pay (ERP-DEC-04)
        PayPeriodEndDateKey int           NOT NULL CONSTRAINT fk_erp_FactPayroll_Date REFERENCES dw.DimDate (DateKey),
        CostCenterCode      varchar(10)   NOT NULL,
        JobFamily           varchar(30)   NOT NULL,
        EarningType         varchar(10)   NOT NULL,
        PaymentDateKey      int           NOT NULL CONSTRAINT fk_erp_FactPayroll_PayDate REFERENCES dw.DimDate (DateKey),
        CostCenterKey       int           NOT NULL CONSTRAINT fk_erp_FactPayroll_CostCenter REFERENCES erp_dw.DimCostCenter (CostCenterKey),
        SchoolKey           int           NOT NULL CONSTRAINT fk_erp_FactPayroll_School REFERENCES dw.DimSchool (SchoolKey),
        Amount              decimal(16,2) NOT NULL,
        WorkerCount         int           NOT NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL,
        CONSTRAINT pk_erp_FactPayroll PRIMARY KEY (PayPeriodEndDateKey, CostCenterCode, JobFamily, EarningType)
    );
    -- Payroll cost by school, and the payroll-to-GL tie-out.
    CREATE INDEX ix_erp_FactPayroll_SchoolKey_Date ON erp_dw.FactPayroll (SchoolKey, PayPeriodEndDateKey) INCLUDE (Amount);
END;
GO
IF OBJECT_ID(N'erp_dw.FactStaffing', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.FactStaffing (
        AssignmentNumber varchar(10)  NOT NULL,
        MonthEndDateKey  int          NOT NULL CONSTRAINT fk_erp_FactStaffing_Date REFERENCES dw.DimDate (DateKey),
        WorkerKey        int          NOT NULL CONSTRAINT fk_erp_FactStaffing_Worker REFERENCES erp_dw.DimWorker (WorkerKey),
        PositionKey      int          NOT NULL CONSTRAINT fk_erp_FactStaffing_Position REFERENCES erp_dw.DimPosition (PositionKey),
        CostCenterKey    int          NOT NULL CONSTRAINT fk_erp_FactStaffing_CostCenter REFERENCES erp_dw.DimCostCenter (CostCenterKey),
        SchoolKey        int          NOT NULL CONSTRAINT fk_erp_FactStaffing_School REFERENCES dw.DimSchool (SchoolKey),
        FTE              decimal(3,2) NOT NULL,
        IsActive         tinyint      NOT NULL,
        IsOnLeave        tinyint      NOT NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL,
        CONSTRAINT pk_erp_FactStaffing PRIMARY KEY (AssignmentNumber, MonthEndDateKey)
    );
    -- FTE and headcount by school and month.
    CREATE INDEX ix_erp_FactStaffing_SchoolKey_Date ON erp_dw.FactStaffing (SchoolKey, MonthEndDateKey) INCLUDE (FTE, IsActive);
END;
GO
