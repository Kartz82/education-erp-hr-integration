/*
    erp_stg.JournalLine (this batch) → erp_dw.FactGLLine, one row per journal line, MERGEd on JeLineId.
    Facts are never deleted: the source never deletes. IsLateAdjustment marks lines updated more than 3 days
    after their accounting date (JNL_LATE_ADJUSTMENT).
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadFactGLLine
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @in int = (SELECT COUNT(*) FROM erp_stg.JournalLine WHERE BatchID = @BatchID);
        WITH s AS (
            SELECT j.JeLineId, YEAR(j.AccountingDate) * 10000 + MONTH(j.AccountingDate) * 100 + DAY(j.AccountingDate) AS AccountingDateKey,
                   COALESCE(a.AccountKey, -1) AS AccountKey, COALESCE(c.CostCenterKey, -1) AS CostCenterKey,
                   CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey,
                   j.CodeCombinationId, j.JeHeaderId, j.JournalSource, ISNULL(j.EnteredDr, 0) AS DebitAmount, ISNULL(j.EnteredCr, 0) AS CreditAmount,
                   ISNULL(j.EnteredDr, 0) - ISNULL(j.EnteredCr, 0) AS NetAmount,
                   CONVERT(bit, CASE WHEN DATEDIFF(day, j.AccountingDate, j.LastUpdateDate) > 3 THEN 1 ELSE 0 END) AS IsLateAdjustment
            FROM erp_stg.JournalLine AS j
            LEFT JOIN erp_dw.DimAccount AS a ON a.CodeCombinationId = j.CodeCombinationId AND a.AccountKey > 0
            LEFT JOIN erp_dw.DimCostCenter AS c ON c.CostCenterCode = a.CostCenterCode AND c.CostCenterKey > 0
            CROSS APPLY erp_dw.fnSchoolKey(c.SchoolID, j.AccountingDate) AS sk
            WHERE j.BatchID = @BatchID
        )
        MERGE erp_dw.FactGLLine AS t
        USING s ON t.JeLineId = s.JeLineId
        WHEN MATCHED AND (t.DebitAmount <> s.DebitAmount OR t.CreditAmount <> s.CreditAmount OR t.AccountKey <> s.AccountKey
                          OR t.CostCenterKey <> s.CostCenterKey OR t.SchoolKey <> s.SchoolKey OR t.AccountingDateKey <> s.AccountingDateKey
                          OR t.IsLateAdjustment <> s.IsLateAdjustment) THEN UPDATE SET
            t.AccountingDateKey = s.AccountingDateKey, t.AccountKey = s.AccountKey, t.CostCenterKey = s.CostCenterKey,
            t.SchoolKey = s.SchoolKey, t.CodeCombinationId = s.CodeCombinationId, t.DebitAmount = s.DebitAmount,
            t.CreditAmount = s.CreditAmount, t.NetAmount = s.NetAmount, t.IsLateAdjustment = s.IsLateAdjustment, t.UpdatedBatchID = @BatchID
        WHEN NOT MATCHED THEN INSERT (JeLineId, AccountingDateKey, AccountKey, CostCenterKey, SchoolKey, CodeCombinationId, JeHeaderId,
                                      JournalSource, DebitAmount, CreditAmount, NetAmount, IsLateAdjustment, InsertedBatchID)
            VALUES (s.JeLineId, s.AccountingDateKey, s.AccountKey, s.CostCenterKey, s.SchoolKey, s.CodeCombinationId, s.JeHeaderId,
                    s.JournalSource, s.DebitAmount, s.CreditAmount, s.NetAmount, s.IsLateAdjustment, @BatchID);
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
