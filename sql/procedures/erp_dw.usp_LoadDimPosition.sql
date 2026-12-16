/*
    Type 1 load of erp_dw.DimPosition from this batch's erp_stg rows: MERGE on PositionCode.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadDimPosition
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @in int = (SELECT COUNT(*) FROM erp_stg.Position WHERE BatchID = @BatchID);
        MERGE erp_dw.DimPosition AS t
        USING (SELECT PositionCode, JobCode, JobTitle, JobFamily, CostCenterCode, BudgetedFTE, RowHash FROM erp_stg.Position WHERE BatchID = @BatchID) AS s
        ON t.PositionCode = s.PositionCode
        WHEN MATCHED AND (t.RowHash IS NULL OR t.RowHash <> s.RowHash) THEN UPDATE SET
            t.JobCode = s.JobCode, t.JobTitle = s.JobTitle, t.JobFamily = s.JobFamily, t.CostCenterCode = s.CostCenterCode,
            t.BudgetedFTE = s.BudgetedFTE, t.RowHash = s.RowHash, t.UpdatedBatchID = @BatchID
        WHEN NOT MATCHED THEN INSERT (PositionCode, JobCode, JobTitle, JobFamily, CostCenterCode, BudgetedFTE, RowHash, InsertedBatchID)
            VALUES (s.PositionCode, s.JobCode, s.JobTitle, s.JobFamily, s.CostCenterCode, s.BudgetedFTE, s.RowHash, @BatchID);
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
