/*
    SCD Type 2 load of erp_dw.DimWorker (02-data-model.md § 3.1). The version chain comes from
    erp_stg.vWorkerVersion: every date-effective assignment row, with the worker's, position's and crosswalk's
    current attributes. The HR system says when each version starts, so no change detection is guessed.
    The proc makes dw match the chain: 1. close or correct versions whose ValidTo or attributes differ (close
    first, so the filtered unique index on IsCurrent never sees two open versions); 2. insert new versions.
    Set-based; running it twice changes nothing.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadDimWorker
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @in int = (SELECT COUNT(*) FROM erp_stg.Assignment WHERE BatchID = @BatchID), @out int = 0;

        SELECT v.*, HASHBYTES('SHA2_256', CONCAT_WS(N'|', v.AssignmentNumber, v.TeacherID, v.PositionCode, v.JobFamily,
                   v.CostCenterCode, CONVERT(nvarchar(10), v.FTE), v.AssignmentStatus, v.SalaryBand,
                   CONVERT(nvarchar(10), v.HireDate), CONVERT(nvarchar(10), v.TerminationDate), N'#')) AS RowHash
        INTO #v
        FROM erp_stg.vWorkerVersion AS v;

        UPDATE t SET
            t.AssignmentNumber = v.AssignmentNumber, t.TeacherID = v.TeacherID, t.PositionCode = v.PositionCode,
            t.JobFamily = v.JobFamily, t.CostCenterCode = v.CostCenterCode, t.FTE = v.FTE, t.AssignmentStatus = v.AssignmentStatus,
            t.SalaryBand = v.SalaryBand, t.HireDate = v.HireDate, t.TerminationDate = v.TerminationDate, t.RowHash = v.RowHash,
            t.ValidTo = v.ValidTo, t.IsCurrent = CASE WHEN v.ValidTo = '9999-12-31' THEN 1 ELSE 0 END, t.UpdatedBatchID = @BatchID
        FROM erp_dw.DimWorker AS t
        JOIN #v AS v ON v.PersonNumber = t.PersonNumber AND v.ValidFrom = t.ValidFrom
        WHERE t.ValidTo <> v.ValidTo OR t.RowHash IS NULL OR t.RowHash <> v.RowHash;
        SET @out += @@ROWCOUNT;

        INSERT erp_dw.DimWorker (PersonNumber, AssignmentNumber, TeacherID, PositionCode, JobFamily, CostCenterCode, FTE,
                                 AssignmentStatus, SalaryBand, HireDate, TerminationDate, RowHash, ValidFrom, ValidTo, IsCurrent, InsertedBatchID)
        SELECT v.PersonNumber, v.AssignmentNumber, v.TeacherID, v.PositionCode, v.JobFamily, v.CostCenterCode, v.FTE,
               v.AssignmentStatus, v.SalaryBand, v.HireDate, v.TerminationDate, v.RowHash, v.ValidFrom, v.ValidTo,
               CASE WHEN v.ValidTo = '9999-12-31' THEN 1 ELSE 0 END, @BatchID
        FROM #v AS v
        WHERE NOT EXISTS (SELECT 1 FROM erp_dw.DimWorker AS t WHERE t.PersonNumber = v.PersonNumber AND t.ValidFrom = v.ValidFrom);
        SET @out += @@ROWCOUNT;

        COMMIT;
        SELECT @in AS RowsIn, @out AS RowsOut, 0 AS RowsRejected;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
