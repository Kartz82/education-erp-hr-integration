/*
    The step catalog (03-etl.md § 1). Both runners read the order from here. Matched on StepName, so it's
    safe to run more than once; rows for steps this repo no longer has are removed.
*/
USE [$(EDW_DB_NAME)];
GO
MERGE erp_etl.Step AS t
USING (VALUES
    ('ExtractCostCenters',                 10, 'Python', 'erp_raw.CostCenter'),
    ('ExtractAccountCombinations',         20, 'Python', 'erp_raw.AccountCombination'),
    ('ExtractSuppliers',                   30, 'Python', 'erp_raw.Supplier'),
    ('ExtractPositions',                   40, 'Python', 'erp_raw.Position'),
    ('ExtractWorkers',                     50, 'Python', 'erp_raw.Worker'),
    ('ExtractWorkerExternalIdentifiers',   60, 'Python', 'erp_raw.WorkerExternalIdentifier'),
    ('ExtractAssignments',                 70, 'Python', 'erp_raw.Assignment'),
    ('ExtractBudgetLines',                 80, 'Python', 'erp_raw.BudgetLine'),
    ('ExtractJournalLines',                90, 'Python', 'erp_raw.JournalLine'),
    ('ExtractInvoices',                   100, 'Python', 'erp_raw.Invoice'),
    ('ExtractInvoiceLines',               110, 'Python', 'erp_raw.InvoiceLine'),
    ('ExtractPayrollResults',             120, 'Python', 'erp_raw.PayrollResult')
) AS s (StepName, StepOrder, StepType, TargetObject)
ON t.StepName = s.StepName
WHEN MATCHED THEN UPDATE SET t.StepOrder = s.StepOrder, t.TargetObject = s.TargetObject
WHEN NOT MATCHED BY TARGET THEN INSERT (StepName, StepOrder, StepType, TargetObject) VALUES (s.StepName, s.StepOrder, s.StepType, s.TargetObject)
WHEN NOT MATCHED BY SOURCE AND NOT EXISTS (SELECT 1 FROM erp_etl.StepRun r WHERE r.StepName = t.StepName) THEN DELETE;
GO
