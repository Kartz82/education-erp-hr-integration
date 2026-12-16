/*
    Type 1 load of erp_dw.DimSupplier from this batch's erp_stg rows: MERGE on SupplierNumber.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadDimSupplier
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @in int = (SELECT COUNT(*) FROM erp_stg.Supplier WHERE BatchID = @BatchID);
        MERGE erp_dw.DimSupplier AS t
        USING (SELECT SupplierNumber, SupplierName, SupplierType, RowHash FROM erp_stg.Supplier WHERE BatchID = @BatchID) AS s
        ON t.SupplierNumber = s.SupplierNumber
        WHEN MATCHED AND (t.RowHash IS NULL OR t.RowHash <> s.RowHash) THEN UPDATE SET
            t.SupplierName = s.SupplierName, t.SupplierType = s.SupplierType, t.RowHash = s.RowHash, t.UpdatedBatchID = @BatchID
        WHEN NOT MATCHED THEN INSERT (SupplierNumber, SupplierName, SupplierType, RowHash, InsertedBatchID)
            VALUES (s.SupplierNumber, s.SupplierName, s.SupplierType, s.RowHash, @BatchID);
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
