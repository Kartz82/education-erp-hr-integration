/*
    erp_stg.PayrollResult (all accepted results) → erp_dw.FactPayroll, summed per pay period, cost center,
    job family and earning type (ERP-DEC-04). It's a derived summary, so it is recomputed whole and MERGEd
    with deletes: a late result or a worker's new version moves money between grains without leaving stale rows.
    Cost center: the labor account's; job family: the worker's version on the period end ('Unknown' if the
    worker hasn't arrived).
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadFactPayroll
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @in int = (SELECT COUNT(*) FROM erp_stg.PayrollResult WHERE BatchID = @BatchID);
        SELECT r.PayPeriodEndDate, COALESCE(a.CostCenterCode, 'UNKNOWN') AS CostCenterCode, COALESCE(w.JobFamily, 'Unknown') AS JobFamily,
               r.EarningType, MAX(r.PaymentDate) AS PaymentDate, SUM(r.Amount) AS Amount, COUNT(DISTINCT r.PersonNumber) AS WorkerCount
        INTO #g
        FROM erp_stg.PayrollResult AS r
        LEFT JOIN erp_stg.AccountCombination AS a ON a.CodeCombinationId = r.CodeCombinationId
        OUTER APPLY (SELECT TOP (1) d.JobFamily FROM erp_dw.DimWorker AS d
                     WHERE d.PersonNumber = r.PersonNumber AND d.WorkerKey > 0 AND d.ValidFrom <= r.PayPeriodEndDate AND r.PayPeriodEndDate < d.ValidTo) AS w
        GROUP BY r.PayPeriodEndDate, COALESCE(a.CostCenterCode, 'UNKNOWN'), COALESCE(w.JobFamily, 'Unknown'), r.EarningType;

        WITH s AS (
            SELECT YEAR(g.PayPeriodEndDate) * 10000 + MONTH(g.PayPeriodEndDate) * 100 + DAY(g.PayPeriodEndDate) AS PayPeriodEndDateKey,
                   g.CostCenterCode, g.JobFamily, g.EarningType,
                   YEAR(g.PaymentDate) * 10000 + MONTH(g.PaymentDate) * 100 + DAY(g.PaymentDate) AS PaymentDateKey,
                   COALESCE(c.CostCenterKey, -1) AS CostCenterKey, CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey,
                   g.Amount, g.WorkerCount
            FROM #g AS g
            LEFT JOIN erp_dw.DimCostCenter AS c ON c.CostCenterCode = g.CostCenterCode AND c.CostCenterKey > 0
            CROSS APPLY erp_dw.fnSchoolKey(c.SchoolID, g.PayPeriodEndDate) AS sk
        )
        MERGE erp_dw.FactPayroll AS t
        USING s ON t.PayPeriodEndDateKey = s.PayPeriodEndDateKey AND t.CostCenterCode = s.CostCenterCode
               AND t.JobFamily = s.JobFamily AND t.EarningType = s.EarningType
        WHEN MATCHED AND (t.Amount <> s.Amount OR t.WorkerCount <> s.WorkerCount OR t.PaymentDateKey <> s.PaymentDateKey
                          OR t.CostCenterKey <> s.CostCenterKey OR t.SchoolKey <> s.SchoolKey) THEN UPDATE SET
            t.Amount = s.Amount, t.WorkerCount = s.WorkerCount, t.PaymentDateKey = s.PaymentDateKey, t.CostCenterKey = s.CostCenterKey,
            t.SchoolKey = s.SchoolKey, t.UpdatedBatchID = @BatchID
        WHEN NOT MATCHED BY TARGET THEN INSERT (PayPeriodEndDateKey, CostCenterCode, JobFamily, EarningType, PaymentDateKey, CostCenterKey,
                                                SchoolKey, Amount, WorkerCount, InsertedBatchID)
            VALUES (s.PayPeriodEndDateKey, s.CostCenterCode, s.JobFamily, s.EarningType, s.PaymentDateKey, s.CostCenterKey,
                    s.SchoolKey, s.Amount, s.WorkerCount, @BatchID)
        WHEN NOT MATCHED BY SOURCE THEN DELETE;
        DECLARE @out int = @@ROWCOUNT;
        COMMIT;
        SELECT @in AS RowsIn, @out AS RowsOut, 0 AS RowsRejected;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
