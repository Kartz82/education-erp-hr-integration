/*
    erp_dw dimensions (02-data-model.md § 3.1). EDW's dw.DimDate and dw.DimSchool are the shared ones
    (ERP-DEC-02); these five belong to finance and HR. Safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
IF OBJECT_ID(N'erp_dw.AccountSegment', N'U') IS NULL
    CREATE TABLE erp_dw.AccountSegment (           -- reference data: segment value names (seed/03_segments.sql)
        SegmentType  varchar(10)   NOT NULL,       -- Fund, Function, Object
        Code         varchar(4)    NOT NULL,
        Name         nvarchar(60)  NOT NULL,
        CONSTRAINT pk_erp_AccountSegment PRIMARY KEY (SegmentType, Code)
    );
GO
IF OBJECT_ID(N'erp_dw.DimCostCenter', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.DimCostCenter (
        CostCenterKey   int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_DimCostCenter PRIMARY KEY,
        CostCenterCode  varchar(10)   NOT NULL,
        CostCenterName  nvarchar(100) NULL,
        CostCenterType  varchar(10)   NULL,          -- School or District (D10)
        SchoolID        varchar(10)   NULL,          -- set for School cost centers only
        RowHash         binary(32)    NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL
    );
    CREATE UNIQUE INDEX uq_erp_DimCostCenter_Code ON erp_dw.DimCostCenter (CostCenterCode);
END;
GO
IF OBJECT_ID(N'erp_dw.DimAccount', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.DimAccount (
        AccountKey        int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_DimAccount PRIMARY KEY,
        CodeCombinationId varchar(20)  NOT NULL,
        Fund              varchar(4)   NULL,  FundName     nvarchar(60) NULL,
        [Function]        varchar(4)   NULL,  FunctionName nvarchar(60) NULL,
        [Object]          varchar(4)   NULL,  ObjectName   nvarchar(60) NULL,
        CostCenterCode    varchar(10)  NULL,
        AccountType       varchar(10)  NULL,
        RowHash           binary(32)   NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL
    );
    CREATE UNIQUE INDEX uq_erp_DimAccount_CodeCombinationId ON erp_dw.DimAccount (CodeCombinationId);
END;
GO
IF OBJECT_ID(N'erp_dw.DimSupplier', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.DimSupplier (
        SupplierKey     int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_DimSupplier PRIMARY KEY,
        SupplierNumber  varchar(10)   NOT NULL,
        SupplierName    nvarchar(150) NULL,
        SupplierType    varchar(12)   NULL,
        RowHash         binary(32)    NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL
    );
    CREATE UNIQUE INDEX uq_erp_DimSupplier_SupplierNumber ON erp_dw.DimSupplier (SupplierNumber);
END;
GO
IF OBJECT_ID(N'erp_dw.DimPosition', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.DimPosition (
        PositionKey     int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_DimPosition PRIMARY KEY,
        PositionCode    varchar(10)   NOT NULL,
        JobCode         varchar(5)    NULL,
        JobTitle        nvarchar(60)  NULL,
        JobFamily       varchar(30)   NULL,
        CostCenterCode  varchar(10)   NULL,
        BudgetedFTE     decimal(3,2)  NULL,
        RowHash         binary(32)    NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL
    );
    CREATE UNIQUE INDEX uq_erp_DimPosition_PositionCode ON erp_dw.DimPosition (PositionCode);
END;
GO
IF OBJECT_ID(N'erp_dw.DimWorker', N'U') IS NULL
BEGIN
    CREATE TABLE erp_dw.DimWorker (                  -- SCD Type 2 from date-effective assignment rows
        WorkerKey        int IDENTITY(1,1) NOT NULL CONSTRAINT pk_erp_DimWorker PRIMARY KEY,
        PersonNumber     varchar(10)  NOT NULL,
        AssignmentNumber varchar(10)  NULL,
        TeacherID        varchar(10)  NULL,          -- EDW TeacherID from the crosswalk; a plain attribute (ERP-DEC-03)
        PositionCode     varchar(10)  NULL,
        JobFamily        varchar(30)  NULL,
        CostCenterCode   varchar(10)  NULL,
        FTE              decimal(3,2) NULL,
        AssignmentStatus varchar(12)  NULL,
        SalaryBand       varchar(12)  NULL,          -- no exact salary and no name in erp_dw (ERP-DEC-04)
        HireDate         date         NULL,
        TerminationDate  date         NULL,
        RowHash          binary(32)   NULL,
        ValidFrom        date         NOT NULL,
        ValidTo          date         NOT NULL,
        IsCurrent        bit          NOT NULL,
        InsertedBatchID int NULL, UpdatedBatchID int NULL
    );
    CREATE UNIQUE INDEX uq_erp_DimWorker_PersonNumber_ValidFrom ON erp_dw.DimWorker (PersonNumber, ValidFrom);
    CREATE UNIQUE INDEX ix_erp_DimWorker_Current ON erp_dw.DimWorker (PersonNumber) WHERE IsCurrent = 1;
END;
GO
