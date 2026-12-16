/*
    erp_dw.DimWorker → erp_dw.FactStaffing: one row per assignment per fiscal month end it was not terminated
    on, up to the batch's AsOfDate. Derived from the dimension, so it's recomputed whole and MERGEd with deletes.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadFactStaffing
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @asof date = (SELECT AsOfDate FROM erp_etl.BatchRun WHERE BatchID = @BatchID);
        DECLARE @in int = (SELECT COUNT(*) FROM erp_dw.DimWorker WHERE WorkerKey > 0);
        WITH s AS (
            SELECT w.AssignmentNumber, d.DateKey AS MonthEndDateKey, w.WorkerKey, COALESCE(p.PositionKey, -1) AS PositionKey,
                   COALESCE(c.CostCenterKey, -1) AS CostCenterKey, CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey,
                   w.FTE, CONVERT(tinyint, CASE WHEN w.AssignmentStatus = 'Active' THEN 1 ELSE 0 END) AS IsActive,
                   CONVERT(tinyint, CASE WHEN w.AssignmentStatus = 'Leave' THEN 1 ELSE 0 END) AS IsOnLeave
            FROM dw.DimDate AS d
            JOIN erp_dw.DimWorker AS w ON w.WorkerKey > 0 AND w.ValidFrom <= d.[Date] AND d.[Date] < w.ValidTo
                                       AND w.AssignmentStatus <> 'Terminated' AND (w.HireDate IS NULL OR w.HireDate <= d.[Date])
            LEFT JOIN erp_dw.DimPosition AS p ON p.PositionCode = w.PositionCode AND p.PositionKey > 0
            LEFT JOIN erp_dw.DimCostCenter AS c ON c.CostCenterCode = w.CostCenterCode AND c.CostCenterKey > 0
            CROSS APPLY erp_dw.fnSchoolKey(c.SchoolID, d.[Date]) AS sk
            WHERE d.DateKey > 0 AND d.[Date] = EOMONTH(d.[Date]) AND d.[Date] <= @asof
        )
        MERGE erp_dw.FactStaffing AS t
        USING s ON t.AssignmentNumber = s.AssignmentNumber AND t.MonthEndDateKey = s.MonthEndDateKey
        WHEN MATCHED AND (t.WorkerKey <> s.WorkerKey OR t.PositionKey <> s.PositionKey OR t.CostCenterKey <> s.CostCenterKey
                          OR t.SchoolKey <> s.SchoolKey OR t.FTE <> s.FTE OR t.IsActive <> s.IsActive OR t.IsOnLeave <> s.IsOnLeave) THEN UPDATE SET
            t.WorkerKey = s.WorkerKey, t.PositionKey = s.PositionKey, t.CostCenterKey = s.CostCenterKey, t.SchoolKey = s.SchoolKey,
            t.FTE = s.FTE, t.IsActive = s.IsActive, t.IsOnLeave = s.IsOnLeave, t.UpdatedBatchID = @BatchID
        WHEN NOT MATCHED BY TARGET THEN INSERT (AssignmentNumber, MonthEndDateKey, WorkerKey, PositionKey, CostCenterKey, SchoolKey, FTE,
                                                IsActive, IsOnLeave, InsertedBatchID)
            VALUES (s.AssignmentNumber, s.MonthEndDateKey, s.WorkerKey, s.PositionKey, s.CostCenterKey, s.SchoolKey, s.FTE,
                    s.IsActive, s.IsOnLeave, @BatchID)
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
