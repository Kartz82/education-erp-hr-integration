/*
    Step 610 (03-etl.md § 6, ERP-DEC-08). One erp_etl.Reconciliation row per entity per batch, rows and money:
      Source → raw    SourceRows (the API's totalResults) = RawRows
      Raw → stg       RawRows = StgRows (accepted) + QuarantinedRows (Rejected; duplicates are part of them)
                      RawAmount (amounts that convert) = StgAmount + QuarantinedAmount; journals as gross (Dr + Cr)
      Stg → dw        DwRows = ExpectedDwRows and DwAmount = ExpectedDwAmount, from content, not "rows written"
                      (EDW DEC-30): a rerun writes nothing and must still pass. FactPayroll is a whole-table summary.
    The rows are committed, then the batch fails if any check fails (EDW DEC-17).
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_etl.usp_Reconcile
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DELETE erp_etl.Reconciliation WHERE BatchID = @BatchID;
        CREATE TABLE #c (Entity varchar(30) PRIMARY KEY, SourceRows int, RawRows int, StgRows int, QuarantinedRows int, DuplicateRows int,
                         RawAmount decimal(16,2), StgAmount decimal(16,2), QuarantinedAmount decimal(16,2),
                         DwRows int NULL, ExpectedDwRows int NULL, DwAmount decimal(16,2) NULL, ExpectedDwAmount decimal(16,2) NULL);
        INSERT #c (Entity, SourceRows, RawRows, StgRows, QuarantinedRows, DuplicateRows, RawAmount, StgAmount, QuarantinedAmount)
        SELECT 'CostCenter',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'costCenters'),
               (SELECT COUNT(*) FROM erp_raw.CostCenter WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.CostCenter WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'CostCenter' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'CostCenter' AND RuleCode LIKE '%[_]DUPLICATE'),
               NULL,
               NULL,
               NULL
        UNION ALL
        SELECT 'AccountCombination',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'accountCombinations'),
               (SELECT COUNT(*) FROM erp_raw.AccountCombination WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.AccountCombination WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'AccountCombination' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'AccountCombination' AND RuleCode LIKE '%[_]DUPLICATE'),
               NULL,
               NULL,
               NULL
        UNION ALL
        SELECT 'Supplier',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'suppliers'),
               (SELECT COUNT(*) FROM erp_raw.Supplier WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.Supplier WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Supplier' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Supplier' AND RuleCode LIKE '%[_]DUPLICATE'),
               NULL,
               NULL,
               NULL
        UNION ALL
        SELECT 'Position',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'positions'),
               (SELECT COUNT(*) FROM erp_raw.Position WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.Position WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Position' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Position' AND RuleCode LIKE '%[_]DUPLICATE'),
               NULL,
               NULL,
               NULL
        UNION ALL
        SELECT 'Worker',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'workers'),
               (SELECT COUNT(*) FROM erp_raw.Worker WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.Worker WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Worker' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Worker' AND RuleCode LIKE '%[_]DUPLICATE'),
               NULL,
               NULL,
               NULL
        UNION ALL
        SELECT 'WorkerExternalIdentifier',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'workerExternalIdentifiers'),
               (SELECT COUNT(*) FROM erp_raw.WorkerExternalIdentifier WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.WorkerExternalIdentifier WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'WorkerExternalIdentifier' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'WorkerExternalIdentifier' AND RuleCode LIKE '%[_]DUPLICATE'),
               NULL,
               NULL,
               NULL
        UNION ALL
        SELECT 'Assignment',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'assignments'),
               (SELECT COUNT(*) FROM erp_raw.Assignment WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.Assignment WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Assignment' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Assignment' AND RuleCode LIKE '%[_]DUPLICATE'),
               NULL,
               NULL,
               NULL
        UNION ALL
        SELECT 'BudgetLine',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'budgetLines'),
               (SELECT COUNT(*) FROM erp_raw.BudgetLine WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.BudgetLine WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'BudgetLine' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'BudgetLine' AND RuleCode LIKE '%[_]DUPLICATE'),
               (SELECT ISNULL(SUM(TRY_CONVERT(decimal(14,2), BudgetAmount)), 0) FROM erp_raw.BudgetLine WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(BudgetAmount), 0) FROM erp_stg.BudgetLine WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(Amount), 0) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'BudgetLine' AND Disposition = 'Rejected')
        UNION ALL
        SELECT 'JournalLine',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'journalLines'),
               (SELECT COUNT(*) FROM erp_raw.JournalLine WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.JournalLine WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'JournalLine' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'JournalLine' AND RuleCode LIKE '%[_]DUPLICATE'),
               (SELECT ISNULL(SUM(ISNULL(TRY_CONVERT(decimal(14,2), EnteredDr), 0) + ISNULL(TRY_CONVERT(decimal(14,2), EnteredCr), 0)), 0) FROM erp_raw.JournalLine WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(ISNULL(EnteredDr, 0) + ISNULL(EnteredCr, 0)), 0) FROM erp_stg.JournalLine WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(Amount), 0) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'JournalLine' AND Disposition = 'Rejected')
        UNION ALL
        SELECT 'Invoice',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'invoices'),
               (SELECT COUNT(*) FROM erp_raw.Invoice WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.Invoice WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Invoice' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Invoice' AND RuleCode LIKE '%[_]DUPLICATE'),
               (SELECT ISNULL(SUM(TRY_CONVERT(decimal(14,2), InvoiceAmount)), 0) FROM erp_raw.Invoice WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(InvoiceAmount), 0) FROM erp_stg.Invoice WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(Amount), 0) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'Invoice' AND Disposition = 'Rejected')
        UNION ALL
        SELECT 'InvoiceLine',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'invoiceLines'),
               (SELECT COUNT(*) FROM erp_raw.InvoiceLine WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.InvoiceLine WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'InvoiceLine' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'InvoiceLine' AND RuleCode LIKE '%[_]DUPLICATE'),
               (SELECT ISNULL(SUM(TRY_CONVERT(decimal(14,2), LineAmount)), 0) FROM erp_raw.InvoiceLine WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(LineAmount), 0) FROM erp_stg.InvoiceLine WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(Amount), 0) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'InvoiceLine' AND Disposition = 'Rejected')
        UNION ALL
        SELECT 'PayrollResult',
               (SELECT ISNULL(MAX(TotalResults), 0) FROM erp_etl.PageManifest WHERE BatchID = @BatchID AND Resource = 'payrollResults'),
               (SELECT COUNT(*) FROM erp_raw.PayrollResult WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_stg.PayrollResult WHERE BatchID = @BatchID),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'PayrollResult' AND Disposition = 'Rejected'),
               (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'PayrollResult' AND RuleCode LIKE '%[_]DUPLICATE'),
               (SELECT ISNULL(SUM(TRY_CONVERT(decimal(14,2), Amount)), 0) FROM erp_raw.PayrollResult WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(Amount), 0) FROM erp_stg.PayrollResult WHERE BatchID = @BatchID),
               (SELECT ISNULL(SUM(Amount), 0) FROM erp_dq.Quarantine WHERE BatchID = @BatchID AND Entity = 'PayrollResult' AND Disposition = 'Rejected');

        UPDATE #c SET ExpectedDwRows = (SELECT COUNT(*) FROM erp_stg.CostCenter WHERE BatchID = @BatchID),
                      DwRows = (SELECT COUNT(*) FROM erp_stg.CostCenter AS s JOIN erp_dw.DimCostCenter AS d ON d.CostCenterCode = s.CostCenterCode AND d.RowHash = s.RowHash
                                WHERE s.BatchID = @BatchID)
        WHERE Entity = 'CostCenter';
        UPDATE #c SET ExpectedDwRows = (SELECT COUNT(*) FROM erp_stg.AccountCombination WHERE BatchID = @BatchID),
                      DwRows = (SELECT COUNT(*) FROM erp_stg.AccountCombination AS s JOIN erp_dw.DimAccount AS d ON d.CodeCombinationId = s.CodeCombinationId AND d.RowHash = s.RowHash
                                WHERE s.BatchID = @BatchID)
        WHERE Entity = 'AccountCombination';
        UPDATE #c SET ExpectedDwRows = (SELECT COUNT(*) FROM erp_stg.Supplier WHERE BatchID = @BatchID),
                      DwRows = (SELECT COUNT(*) FROM erp_stg.Supplier AS s JOIN erp_dw.DimSupplier AS d ON d.SupplierNumber = s.SupplierNumber AND d.RowHash = s.RowHash
                                WHERE s.BatchID = @BatchID)
        WHERE Entity = 'Supplier';
        UPDATE #c SET ExpectedDwRows = (SELECT COUNT(*) FROM erp_stg.Position WHERE BatchID = @BatchID),
                      DwRows = (SELECT COUNT(*) FROM erp_stg.Position AS s JOIN erp_dw.DimPosition AS d ON d.PositionCode = s.PositionCode AND d.RowHash = s.RowHash
                                WHERE s.BatchID = @BatchID)
        WHERE Entity = 'Position';

        WITH v AS (SELECT * FROM erp_stg.vWorkerVersion WHERE AssignmentNumber IN (SELECT AssignmentNumber FROM erp_stg.Assignment WHERE BatchID = @BatchID))
        UPDATE #c SET ExpectedDwRows = (SELECT COUNT(*) FROM v),
                      DwRows = (SELECT COUNT(*) FROM v JOIN erp_dw.DimWorker AS d ON d.PersonNumber = v.PersonNumber AND d.ValidFrom = v.ValidFrom
                                AND d.ValidTo = v.ValidTo AND d.PositionCode = v.PositionCode AND d.CostCenterCode = v.CostCenterCode
                                AND d.FTE = v.FTE AND d.AssignmentStatus = v.AssignmentStatus)
        WHERE Entity = 'Assignment';

        UPDATE #c SET ExpectedDwRows = (SELECT COUNT(*) FROM erp_stg.BudgetLine WHERE BatchID = @BatchID),
                      ExpectedDwAmount = (SELECT ISNULL(SUM(BudgetAmount), 0) FROM erp_stg.BudgetLine WHERE BatchID = @BatchID),
                      DwRows = m.n, DwAmount = m.amt
        FROM (SELECT COUNT(*) AS n, ISNULL(SUM(f.BudgetAmount), 0) AS amt FROM erp_stg.BudgetLine AS s
              JOIN erp_dw.FactBudget AS f ON f.CodeCombinationId = s.CodeCombinationId
               AND f.PeriodDateKey = YEAR(s.PeriodEndDate) * 10000 + MONTH(s.PeriodEndDate) * 100 + DAY(s.PeriodEndDate)
               AND f.BudgetAmount = s.BudgetAmount
              WHERE s.BatchID = @BatchID) AS m
        WHERE Entity = 'BudgetLine';

        UPDATE #c SET ExpectedDwRows = (SELECT COUNT(*) FROM erp_stg.JournalLine WHERE BatchID = @BatchID),
                      ExpectedDwAmount = (SELECT ISNULL(SUM(ISNULL(EnteredDr, 0) + ISNULL(EnteredCr, 0)), 0) FROM erp_stg.JournalLine WHERE BatchID = @BatchID),
                      DwRows = m.n, DwAmount = m.amt
        FROM (SELECT COUNT(*) AS n, ISNULL(SUM(f.DebitAmount + f.CreditAmount), 0) AS amt FROM erp_stg.JournalLine AS s
              JOIN erp_dw.FactGLLine AS f ON f.JeLineId = s.JeLineId AND f.DebitAmount = ISNULL(s.EnteredDr, 0) AND f.CreditAmount = ISNULL(s.EnteredCr, 0)
              WHERE s.BatchID = @BatchID) AS m
        WHERE Entity = 'JournalLine';

        UPDATE #c SET ExpectedDwRows = (SELECT COUNT(*) FROM erp_stg.InvoiceLine WHERE BatchID = @BatchID),
                      ExpectedDwAmount = (SELECT ISNULL(SUM(LineAmount), 0) FROM erp_stg.InvoiceLine WHERE BatchID = @BatchID),
                      DwRows = m.n, DwAmount = m.amt
        FROM (SELECT COUNT(*) AS n, ISNULL(SUM(f.LineAmount), 0) AS amt FROM erp_stg.InvoiceLine AS s
              JOIN erp_dw.FactInvoiceLine AS f ON f.InvoiceId = s.InvoiceId AND f.LineNumber = s.LineNumber AND f.LineAmount = s.LineAmount
              WHERE s.BatchID = @BatchID) AS m
        WHERE Entity = 'InvoiceLine';

        UPDATE #c SET ExpectedDwRows = (SELECT COUNT(*) FROM (SELECT DISTINCT r.PayPeriodEndDate, COALESCE(a.CostCenterCode, 'UNKNOWN') AS cc,
                                                                     r.EarningType, COALESCE(w.JobFamily, 'Unknown') AS fam
                                                              FROM erp_stg.PayrollResult AS r
                                                              LEFT JOIN erp_stg.AccountCombination AS a ON a.CodeCombinationId = r.CodeCombinationId
                                                              OUTER APPLY (SELECT TOP (1) d.JobFamily FROM erp_dw.DimWorker AS d WHERE d.PersonNumber = r.PersonNumber
                                                                           AND d.WorkerKey > 0 AND d.ValidFrom <= r.PayPeriodEndDate AND r.PayPeriodEndDate < d.ValidTo) AS w) AS g),
                      ExpectedDwAmount = (SELECT ISNULL(SUM(Amount), 0) FROM erp_stg.PayrollResult),
                      DwRows = (SELECT COUNT(*) FROM erp_dw.FactPayroll),
                      DwAmount = (SELECT ISNULL(SUM(Amount), 0) FROM erp_dw.FactPayroll)
        WHERE Entity = 'PayrollResult';

        INSERT erp_etl.Reconciliation (BatchID, Entity, SourceRows, RawRows, StgRows, QuarantinedRows, DuplicateRows, DwRows, ExpectedDwRows,
                                       RawAmount, StgAmount, QuarantinedAmount, DwAmount, ExpectedDwAmount, Status)
        SELECT @BatchID, Entity, SourceRows, RawRows, StgRows, QuarantinedRows, DuplicateRows, DwRows, ExpectedDwRows,
               RawAmount, StgAmount, QuarantinedAmount, DwAmount, ExpectedDwAmount,
               CASE WHEN SourceRows = RawRows AND RawRows = StgRows + QuarantinedRows
                     AND (RawAmount IS NULL OR RawAmount = StgAmount + QuarantinedAmount)
                     AND (ExpectedDwRows IS NULL OR (DwRows = ExpectedDwRows AND ISNULL(DwAmount, 0) = ISNULL(ExpectedDwAmount, 0)))
                    THEN 'Pass' ELSE 'Fail' END
        FROM #c;
        DECLARE @failed int = (SELECT COUNT(*) FROM erp_etl.Reconciliation WHERE BatchID = @BatchID AND Status = 'Fail');
        COMMIT;
        IF @failed > 0
        BEGIN
            DECLARE @msg nvarchar(400) = CONCAT(N'Reconciliation failed for ', @failed, N' entities in batch ', @BatchID, N'.');
            THROW 50300, @msg, 1;
        END;
        SELECT (SELECT COUNT(*) FROM #c) AS RowsIn, (SELECT COUNT(*) FROM #c) - @failed AS RowsOut, @failed AS RowsRejected;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
