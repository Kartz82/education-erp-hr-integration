/*
    erp_stg.BudgetLine (this batch) → erp_dw.FactBudget, MERGEd on CodeCombinationId + period end.
    A revision replaces the original. Keys: the account (-1 if it hasn't arrived, re-keyed by step 560), its
    cost center, and the EDW school version for the period end (ERP-DEC-15; -1 for District, D10).
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadFactBudget
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @in int = (SELECT COUNT(*) FROM erp_stg.BudgetLine WHERE BatchID = @BatchID);
        WITH s AS (
            SELECT b.CodeCombinationId, YEAR(b.PeriodEndDate) * 10000 + MONTH(b.PeriodEndDate) * 100 + DAY(b.PeriodEndDate) AS PeriodDateKey,
                   COALESCE(a.AccountKey, -1) AS AccountKey, COALESCE(c.CostCenterKey, -1) AS CostCenterKey,
                   CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey, b.BudgetAmount
            FROM erp_stg.BudgetLine AS b
            LEFT JOIN erp_dw.DimAccount AS a ON a.CodeCombinationId = b.CodeCombinationId AND a.AccountKey > 0
            LEFT JOIN erp_dw.DimCostCenter AS c ON c.CostCenterCode = a.CostCenterCode AND c.CostCenterKey > 0
            CROSS APPLY erp_dw.fnSchoolKey(c.SchoolID, b.PeriodEndDate) AS sk
            WHERE b.BatchID = @BatchID
        )
        MERGE erp_dw.FactBudget AS t
        USING s ON t.CodeCombinationId = s.CodeCombinationId AND t.PeriodDateKey = s.PeriodDateKey
        WHEN MATCHED AND (t.BudgetAmount <> s.BudgetAmount OR t.AccountKey <> s.AccountKey OR t.CostCenterKey <> s.CostCenterKey
                          OR t.SchoolKey <> s.SchoolKey) THEN UPDATE SET
            t.BudgetAmount = s.BudgetAmount, t.AccountKey = s.AccountKey, t.CostCenterKey = s.CostCenterKey, t.SchoolKey = s.SchoolKey,
            t.UpdatedBatchID = @BatchID
        WHEN NOT MATCHED THEN INSERT (CodeCombinationId, PeriodDateKey, AccountKey, CostCenterKey, SchoolKey, BudgetAmount, InsertedBatchID)
            VALUES (s.CodeCombinationId, s.PeriodDateKey, s.AccountKey, s.CostCenterKey, s.SchoolKey, s.BudgetAmount, @BatchID);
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
