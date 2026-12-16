/*
    Type 1 load of erp_dw.DimCostCenter from this batch's erp_stg rows: MERGE on CostCenterCode, update only
    when RowHash changed. Running it twice changes nothing. Returns RowsIn, RowsOut (rows written).
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadDimCostCenter
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @in int = (SELECT COUNT(*) FROM erp_stg.CostCenter WHERE BatchID = @BatchID);
        MERGE erp_dw.DimCostCenter AS t
        USING (SELECT CostCenterCode, CostCenterName, CostCenterType, SchoolID, RowHash FROM erp_stg.CostCenter WHERE BatchID = @BatchID) AS s
        ON t.CostCenterCode = s.CostCenterCode
        WHEN MATCHED AND (t.RowHash IS NULL OR t.RowHash <> s.RowHash) THEN UPDATE SET
            t.CostCenterName = s.CostCenterName, t.CostCenterType = s.CostCenterType, t.SchoolID = s.SchoolID,
            t.RowHash = s.RowHash, t.UpdatedBatchID = @BatchID
        WHEN NOT MATCHED THEN INSERT (CostCenterCode, CostCenterName, CostCenterType, SchoolID, RowHash, InsertedBatchID)
            VALUES (s.CostCenterCode, s.CostCenterName, s.CostCenterType, s.SchoolID, s.RowHash, @BatchID);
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
