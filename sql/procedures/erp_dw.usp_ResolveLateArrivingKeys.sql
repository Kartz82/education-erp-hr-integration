/*
    Step 560 (EDW DEC-20 pattern). Facts that loaded with an unknown account or supplier (key -1) get their
    key once the member arrives; their quarantine copies become Resolved. A copy still LoadedAsUnknown more
    than 10 weekdays after its record date (to the batch's AsOfDate) is reported as an Orphan and stays loaded.
    Finance runs through the summer, so the grace period counts weekdays, not school days.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_ResolveLateArrivingKeys
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @asof date = (SELECT AsOfDate FROM erp_etl.BatchRun WHERE BatchID = @BatchID);
        DECLARE @in int = (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE Disposition IN ('LoadedAsUnknown', 'Orphan')), @out int = 0;

        UPDATE f SET f.AccountKey = a.AccountKey, f.CostCenterKey = COALESCE(c.CostCenterKey, -1),
                     f.SchoolKey = CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END, f.UpdatedBatchID = @BatchID
        FROM erp_dw.FactGLLine AS f
        JOIN erp_dw.DimAccount AS a ON a.CodeCombinationId = f.CodeCombinationId AND a.AccountKey > 0
        LEFT JOIN erp_dw.DimCostCenter AS c ON c.CostCenterCode = a.CostCenterCode AND c.CostCenterKey > 0
        CROSS APPLY erp_dw.fnSchoolKey(c.SchoolID, DATEFROMPARTS(f.AccountingDateKey / 10000, f.AccountingDateKey / 100 % 100, f.AccountingDateKey % 100)) AS sk
        WHERE f.AccountKey = -1;

        UPDATE f SET f.AccountKey = a.AccountKey, f.CostCenterKey = COALESCE(c.CostCenterKey, -1),
                     f.SchoolKey = CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END, f.UpdatedBatchID = @BatchID
        FROM erp_dw.FactBudget AS f
        JOIN erp_dw.DimAccount AS a ON a.CodeCombinationId = f.CodeCombinationId AND a.AccountKey > 0
        LEFT JOIN erp_dw.DimCostCenter AS c ON c.CostCenterCode = a.CostCenterCode AND c.CostCenterKey > 0
        CROSS APPLY erp_dw.fnSchoolKey(c.SchoolID, DATEFROMPARTS(f.PeriodDateKey / 10000, f.PeriodDateKey / 100 % 100, f.PeriodDateKey % 100)) AS sk
        WHERE f.AccountKey = -1;

        UPDATE f SET f.AccountKey = a.AccountKey, f.CostCenterKey = COALESCE(c.CostCenterKey, -1),
                     f.SchoolKey = CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END, f.UpdatedBatchID = @BatchID
        FROM erp_dw.FactInvoiceLine AS f
        JOIN erp_dw.DimAccount AS a ON a.CodeCombinationId = f.CodeCombinationId AND a.AccountKey > 0
        LEFT JOIN erp_dw.DimCostCenter AS c ON c.CostCenterCode = a.CostCenterCode AND c.CostCenterKey > 0
        CROSS APPLY erp_dw.fnSchoolKey(c.SchoolID, DATEFROMPARTS(f.InvoiceDateKey / 10000, f.InvoiceDateKey / 100 % 100, f.InvoiceDateKey % 100)) AS sk
        WHERE f.AccountKey = -1;

        UPDATE f SET f.SupplierKey = s.SupplierKey, f.UpdatedBatchID = @BatchID
        FROM erp_dw.FactInvoiceLine AS f
        JOIN erp_dw.DimSupplier AS s ON s.SupplierNumber = f.SupplierNumber AND s.SupplierKey > 0
        WHERE f.SupplierKey = -1;

        -- Quarantine copies whose member has arrived.
        UPDATE q SET q.Disposition = 'Resolved', q.ResolvedBatchID = @BatchID
        FROM erp_dq.Quarantine AS q
        WHERE q.Disposition IN ('LoadedAsUnknown', 'Orphan') AND (
               (q.RuleCode IN ('BUD_UNKNOWN_ACCOUNT', 'JNL_UNKNOWN_ACCOUNT', 'INL_UNKNOWN_ACCOUNT')
                AND EXISTS (SELECT 1 FROM erp_dw.DimAccount a WHERE a.AccountKey > 0 AND a.CodeCombinationId = JSON_VALUE(q.PayloadJson, '$.CodeCombinationId')))
            OR (q.RuleCode = 'INV_UNKNOWN_SUPPLIER'
                AND EXISTS (SELECT 1 FROM erp_dw.DimSupplier s WHERE s.SupplierKey > 0 AND s.SupplierNumber = JSON_VALUE(q.PayloadJson, '$.SupplierNumber')))
            OR (q.RuleCode = 'PAY_UNKNOWN_WORKER'
                AND EXISTS (SELECT 1 FROM erp_stg.Worker w WHERE w.PersonNumber = JSON_VALUE(q.PayloadJson, '$.PersonNumber')))
            OR (q.RuleCode = 'ASG_UNKNOWN_COST_CENTER'
                AND EXISTS (SELECT 1 FROM erp_dw.DimCostCenter c WHERE c.CostCenterKey > 0 AND c.CostCenterCode = JSON_VALUE(q.PayloadJson, '$.CostCenterCode')))
            OR (q.RuleCode = 'CC_UNKNOWN_SCHOOL'
                AND EXISTS (SELECT 1 FROM dw.DimSchool d WHERE d.SchoolKey > 0 AND d.SchoolID = JSON_VALUE(q.PayloadJson, '$.SchoolID'))));
        SET @out += @@ROWCOUNT;

        -- Orphans: still unknown more than 10 weekdays after the record's own date.
        UPDATE q SET q.Disposition = 'Orphan'
        FROM erp_dq.Quarantine AS q
        WHERE q.Disposition = 'LoadedAsUnknown'
          AND (SELECT COUNT(*) FROM dw.DimDate AS d WHERE d.DateKey > 0 AND d.IsWeekend = 0 AND d.[Date] > q.RecordDate AND d.[Date] <= @asof) > 10;

        COMMIT;
        SELECT @in AS RowsIn, @out AS RowsOut, (SELECT COUNT(*) FROM erp_dq.Quarantine WHERE Disposition = 'Orphan') AS RowsRejected;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
