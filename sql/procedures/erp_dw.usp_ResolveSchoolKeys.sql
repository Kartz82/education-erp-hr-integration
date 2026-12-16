/*
    Step 570 (ERP-DEC-07). Every fact's SchoolKey is re-pointed to the EDW dw.DimSchool version valid on its
    date (ERP-DEC-15), because EDW can split a school into a new version (a new principal) or renumber its keys
    after a rebuild. Only rows whose key is wrong are updated, so a second run finds none.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_ResolveSchoolKeys
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @out int = 0;
        UPDATE f SET f.SchoolKey = x.SchoolKey, f.UpdatedBatchID = @BatchID
        FROM erp_dw.FactBudget AS f
        JOIN erp_dw.DimCostCenter AS c ON c.CostCenterKey = f.CostCenterKey
        CROSS APPLY (SELECT CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey
                     FROM erp_dw.fnSchoolKey(c.SchoolID, DATEFROMPARTS(f.PeriodDateKey / 10000, f.PeriodDateKey / 100 % 100, f.PeriodDateKey % 100)) AS sk) AS x
        WHERE f.SchoolKey <> x.SchoolKey;
        SET @out += @@ROWCOUNT;

        UPDATE f SET f.SchoolKey = x.SchoolKey, f.UpdatedBatchID = @BatchID
        FROM erp_dw.FactGLLine AS f
        JOIN erp_dw.DimCostCenter AS c ON c.CostCenterKey = f.CostCenterKey
        CROSS APPLY (SELECT CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey
                     FROM erp_dw.fnSchoolKey(c.SchoolID, DATEFROMPARTS(f.AccountingDateKey / 10000, f.AccountingDateKey / 100 % 100, f.AccountingDateKey % 100)) AS sk) AS x
        WHERE f.SchoolKey <> x.SchoolKey;
        SET @out += @@ROWCOUNT;

        UPDATE f SET f.SchoolKey = x.SchoolKey, f.UpdatedBatchID = @BatchID
        FROM erp_dw.FactInvoiceLine AS f
        JOIN erp_dw.DimCostCenter AS c ON c.CostCenterKey = f.CostCenterKey
        CROSS APPLY (SELECT CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey
                     FROM erp_dw.fnSchoolKey(c.SchoolID, DATEFROMPARTS(f.InvoiceDateKey / 10000, f.InvoiceDateKey / 100 % 100, f.InvoiceDateKey % 100)) AS sk) AS x
        WHERE f.SchoolKey <> x.SchoolKey;
        SET @out += @@ROWCOUNT;

        UPDATE f SET f.SchoolKey = x.SchoolKey, f.UpdatedBatchID = @BatchID
        FROM erp_dw.FactPayroll AS f
        JOIN erp_dw.DimCostCenter AS c ON c.CostCenterKey = f.CostCenterKey
        CROSS APPLY (SELECT CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey
                     FROM erp_dw.fnSchoolKey(c.SchoolID, DATEFROMPARTS(f.PayPeriodEndDateKey / 10000, f.PayPeriodEndDateKey / 100 % 100, f.PayPeriodEndDateKey % 100)) AS sk) AS x
        WHERE f.SchoolKey <> x.SchoolKey;
        SET @out += @@ROWCOUNT;

        UPDATE f SET f.SchoolKey = x.SchoolKey, f.UpdatedBatchID = @BatchID
        FROM erp_dw.FactStaffing AS f
        JOIN erp_dw.DimCostCenter AS c ON c.CostCenterKey = f.CostCenterKey
        CROSS APPLY (SELECT CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey
                     FROM erp_dw.fnSchoolKey(c.SchoolID, DATEFROMPARTS(f.MonthEndDateKey / 10000, f.MonthEndDateKey / 100 % 100, f.MonthEndDateKey % 100)) AS sk) AS x
        WHERE f.SchoolKey <> x.SchoolKey;
        SET @out += @@ROWCOUNT;

        COMMIT;
        SELECT CAST(NULL AS int) AS RowsIn, @out AS RowsOut, 0 AS RowsRejected;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
