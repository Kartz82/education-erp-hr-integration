/*
    Records an attempt of a step and returns its StepRunID. @Status 'Skipped' records a step that
    already succeeded earlier in this batch (resume), closed at once.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_etl.usp_StartStep
    @BatchID   int,
    @StepName  varchar(60),
    @Status    varchar(10) = 'Running',
    @StepRunID int = NULL OUTPUT
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @attempt int = 1 + ISNULL((SELECT MAX(Attempt) FROM erp_etl.StepRun WITH (UPDLOCK, HOLDLOCK)
                                           WHERE BatchID = @BatchID AND StepName = @StepName), 0);
        INSERT erp_etl.StepRun (BatchID, StepName, Attempt, StepOrder, Status, EndedAt)
        SELECT @BatchID, @StepName, @attempt, StepOrder, @Status,
               CASE WHEN @Status = 'Skipped' THEN SYSUTCDATETIME() END
        FROM erp_etl.Step WHERE StepName = @StepName;
        IF @@ROWCOUNT = 0 THROW 50020, N'Unknown step name.', 1;
        SET @StepRunID = SCOPE_IDENTITY();
        COMMIT;
        SELECT @StepRunID AS StepRunID;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
