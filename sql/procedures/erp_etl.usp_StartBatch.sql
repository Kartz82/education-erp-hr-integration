/*
    Starts an ERP batch and returns its BatchID (03-etl.md § 3).
    - The EDW gate (ERP-DEC-07): refuses unless EDW's latest batch in etl.BatchRun is Succeeded, and records
      it as EdwBatchID. It only reads EDW's table.
    - Refuses while the latest ERP batch is Failed or still Running: it has to be resumed first.
    - A Full batch loads empty erp_* schemas (EDW DEC-26). An Incremental batch needs an earlier batch and an
      AsOfDate no earlier than the latest one.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_etl.usp_StartBatch
    @BatchType    varchar(12),
    @AsOfDate     date,
    @Orchestrator varchar(20) = 'PythonRunner',
    @BatchID      int = NULL OUTPUT
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @edw int, @edwStatus varchar(10), @last int, @lastStatus varchar(10), @lastAsOf date, @msg nvarchar(400);
        SELECT TOP (1) @edw = BatchID, @edwStatus = Status FROM etl.BatchRun ORDER BY BatchID DESC;
        IF @edw IS NULL OR @edwStatus <> 'Succeeded'
        BEGIN
            SET @msg = CONCAT(N'EDW''s latest batch (', COALESCE(CONVERT(nvarchar(10), @edw), N'none'), N') is ',
                              COALESCE(@edwStatus, N'missing'), N'. ERP runs only after a succeeded EDW batch.');
            THROW 50005, @msg, 1;
        END;

        SELECT TOP (1) @last = BatchID, @lastStatus = Status, @lastAsOf = AsOfDate
        FROM erp_etl.BatchRun WITH (UPDLOCK, HOLDLOCK)
        ORDER BY BatchID DESC;
        IF @lastStatus IN ('Failed', 'Running')
        BEGIN
            SET @msg = CONCAT(N'ERP batch ', @last, N' is ', @lastStatus, N'. Resume it before starting a new batch.');
            THROW 50001, @msg, 1;
        END;
        IF @BatchType = 'Full' AND @last IS NOT NULL
            THROW 50002, N'A Full batch loads empty erp_* schemas. Use an Incremental batch, or make rebuild to start over.', 1;
        IF @BatchType = 'Incremental' AND @last IS NULL
            THROW 50003, N'No ERP batch has run yet. Start with a Full batch.', 1;
        IF @BatchType = 'Incremental' AND @AsOfDate < @lastAsOf
        BEGIN
            SET @msg = CONCAT(N'AsOfDate ', CONVERT(char(10), @AsOfDate, 23), N' is before the latest batch''s ', CONVERT(char(10), @lastAsOf, 23), N'.');
            THROW 50004, @msg, 1;
        END;

        INSERT erp_etl.BatchRun (BatchType, AsOfDate, Orchestrator, Status, EdwBatchID)
        VALUES (@BatchType, @AsOfDate, @Orchestrator, 'Running', @edw);
        SET @BatchID = SCOPE_IDENTITY();
        COMMIT;
        SELECT @BatchID AS BatchID;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
