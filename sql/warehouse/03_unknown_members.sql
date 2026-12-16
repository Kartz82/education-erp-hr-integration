/*
    The unknown member (key -1) of each ERP dimension (EDW pattern): facts never hold a NULL key.
    EDW's dw.DimDate and dw.DimSchool already have theirs. Safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
IF NOT EXISTS (SELECT 1 FROM erp_dw.DimCostCenter WHERE CostCenterKey = -1)
BEGIN
    SET IDENTITY_INSERT erp_dw.DimCostCenter ON;
    INSERT erp_dw.DimCostCenter (CostCenterKey, CostCenterCode, CostCenterName, CostCenterType) VALUES (-1, 'UNKNOWN', N'Unknown', 'Unknown');
    SET IDENTITY_INSERT erp_dw.DimCostCenter OFF;
END;
IF NOT EXISTS (SELECT 1 FROM erp_dw.DimAccount WHERE AccountKey = -1)
BEGIN
    SET IDENTITY_INSERT erp_dw.DimAccount ON;
    INSERT erp_dw.DimAccount (AccountKey, CodeCombinationId, AccountType) VALUES (-1, 'UNKNOWN', 'Unknown');
    SET IDENTITY_INSERT erp_dw.DimAccount OFF;
END;
IF NOT EXISTS (SELECT 1 FROM erp_dw.DimSupplier WHERE SupplierKey = -1)
BEGIN
    SET IDENTITY_INSERT erp_dw.DimSupplier ON;
    INSERT erp_dw.DimSupplier (SupplierKey, SupplierNumber, SupplierName) VALUES (-1, 'UNKNOWN', N'Unknown');
    SET IDENTITY_INSERT erp_dw.DimSupplier OFF;
END;
IF NOT EXISTS (SELECT 1 FROM erp_dw.DimPosition WHERE PositionKey = -1)
BEGIN
    SET IDENTITY_INSERT erp_dw.DimPosition ON;
    INSERT erp_dw.DimPosition (PositionKey, PositionCode, JobTitle) VALUES (-1, 'UNKNOWN', N'Unknown');
    SET IDENTITY_INSERT erp_dw.DimPosition OFF;
END;
IF NOT EXISTS (SELECT 1 FROM erp_dw.DimWorker WHERE WorkerKey = -1)
BEGIN
    SET IDENTITY_INSERT erp_dw.DimWorker ON;
    INSERT erp_dw.DimWorker (WorkerKey, PersonNumber, JobFamily, ValidFrom, ValidTo, IsCurrent) VALUES (-1, 'UNKNOWN', 'Unknown', '1900-01-01', '9999-12-31', 1);
    SET IDENTITY_INSERT erp_dw.DimWorker OFF;
END;
GO
