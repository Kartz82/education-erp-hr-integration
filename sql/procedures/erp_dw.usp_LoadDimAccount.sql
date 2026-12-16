/*
    Type 1 load of erp_dw.DimAccount from this batch's erp_stg rows, with segment names from
    erp_dw.AccountSegment. MERGE on CodeCombinationId; update only when RowHash changed.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadDimAccount
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @in int = (SELECT COUNT(*) FROM erp_stg.AccountCombination WHERE BatchID = @BatchID);
        MERGE erp_dw.DimAccount AS t
        USING (
            SELECT a.CodeCombinationId, a.Fund, f.Name AS FundName, a.[Function], fn.Name AS FunctionName, a.[Object], o.Name AS ObjectName,
                   a.CostCenterCode, a.AccountType, a.RowHash
            FROM erp_stg.AccountCombination AS a
            LEFT JOIN erp_dw.AccountSegment AS f  ON f.SegmentType = 'Fund' AND f.Code = a.Fund
            LEFT JOIN erp_dw.AccountSegment AS fn ON fn.SegmentType = 'Function' AND fn.Code = a.[Function]
            LEFT JOIN erp_dw.AccountSegment AS o  ON o.SegmentType = 'Object' AND o.Code = a.[Object]
            WHERE a.BatchID = @BatchID
        ) AS s
        ON t.CodeCombinationId = s.CodeCombinationId
        WHEN MATCHED AND (t.RowHash IS NULL OR t.RowHash <> s.RowHash) THEN UPDATE SET
            t.Fund = s.Fund, t.FundName = s.FundName, t.[Function] = s.[Function], t.FunctionName = s.FunctionName,
            t.[Object] = s.[Object], t.ObjectName = s.ObjectName, t.CostCenterCode = s.CostCenterCode,
            t.AccountType = s.AccountType, t.RowHash = s.RowHash, t.UpdatedBatchID = @BatchID
        WHEN NOT MATCHED THEN INSERT (CodeCombinationId, Fund, FundName, [Function], FunctionName, [Object], ObjectName,
                                      CostCenterCode, AccountType, RowHash, InsertedBatchID)
            VALUES (s.CodeCombinationId, s.Fund, s.FundName, s.[Function], s.FunctionName, s.[Object], s.ObjectName,
                    s.CostCenterCode, s.AccountType, s.RowHash, @BatchID);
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
