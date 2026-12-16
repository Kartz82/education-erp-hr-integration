/*
    Shared lookups and reporting views. Safe to run more than once (CREATE OR ALTER).
*/
USE [$(EDW_DB_NAME)];
GO
/*  The EDW school version for a date (ERP-DEC-07, ERP-DEC-15): the version valid on that date; for a date
    before the school's first version (EDW's history starts on the first school day, the fiscal year on
    1 July), the first version; -1 if the school has no version at all or @SchoolID is NULL (District). */
CREATE OR ALTER FUNCTION erp_dw.fnSchoolKey (@SchoolID varchar(10), @Date date)
RETURNS TABLE
AS RETURN
    SELECT COALESCE(
        (SELECT TOP (1) d.SchoolKey FROM dw.DimSchool AS d
         WHERE d.SchoolID = @SchoolID AND d.SchoolKey > 0 AND d.ValidFrom <= @Date AND @Date < d.ValidTo ORDER BY d.ValidFrom DESC),
        (SELECT TOP (1) d.SchoolKey FROM dw.DimSchool AS d
         WHERE d.SchoolID = @SchoolID AND d.SchoolKey > 0 AND @Date < d.ValidFrom ORDER BY d.ValidFrom),
        -1) AS SchoolKey;
GO
/*  The DimWorker version chain from every date-effective assignment row in erp_stg (EDW DEC-07 pattern),
    with the worker's Type 1 attributes, the position's job family and the crosswalk's TeacherID. One
    definition for the load and the reconciliation. */
CREATE OR ALTER VIEW erp_stg.vWorkerVersion
AS
    SELECT a.PersonNumber, a.AssignmentNumber, x.IdentifierValue AS TeacherID, a.PositionCode,
           COALESCE(p.JobFamily, 'Unknown') AS JobFamily, a.CostCenterCode, a.FTE, a.AssignmentStatus,
           CASE WHEN a.SalaryAmount < 40000 THEN 'Under 40k'
                WHEN a.SalaryAmount >= 100000 THEN '100k+'
                ELSE CONCAT(CONVERT(int, FLOOR(a.SalaryAmount / 10000)) * 10, '-', CONVERT(int, FLOOR(a.SalaryAmount / 10000)) * 10 + 10, 'k') END AS SalaryBand,
           w.HireDate, w.TerminationDate,
           a.EffectiveStartDate AS ValidFrom,
           COALESCE(LEAD(a.EffectiveStartDate) OVER (PARTITION BY a.AssignmentNumber ORDER BY a.EffectiveStartDate),
                    CONVERT(date, '9999-12-31')) AS ValidTo
    FROM erp_stg.Assignment AS a
    LEFT JOIN erp_stg.Worker AS w ON w.PersonNumber = a.PersonNumber
    LEFT JOIN erp_stg.Position AS p ON p.PositionCode = a.PositionCode
    LEFT JOIN erp_stg.WorkerExternalIdentifier AS x ON x.PersonNumber = a.PersonNumber AND x.IdentifierType = 'SIS_STAFF_ID';
GO
/*  Budget against actual per cost center (school or district), fiscal month, fund and function.
    Actual = NetAmount on expense accounts; the month is the period's last day. */
CREATE OR ALTER VIEW erp_dw.vBudgetVsActual
AS
    WITH a AS (
        SELECT f.CostCenterKey, f.SchoolKey, (f.AccountingDateKey / 100) * 100 + DAY(EOMONTH(d.[Date])) AS PeriodDateKey,
               acc.Fund, acc.[Function], SUM(f.NetAmount) AS ActualAmount
        FROM erp_dw.FactGLLine AS f
        JOIN erp_dw.DimAccount AS acc ON acc.AccountKey = f.AccountKey
        JOIN dw.DimDate AS d ON d.DateKey = f.AccountingDateKey
        WHERE acc.AccountType = 'Expense'
        GROUP BY f.CostCenterKey, f.SchoolKey, (f.AccountingDateKey / 100) * 100 + DAY(EOMONTH(d.[Date])), acc.Fund, acc.[Function]
    ), b AS (
        SELECT f.CostCenterKey, f.SchoolKey, f.PeriodDateKey, acc.Fund, acc.[Function], SUM(f.BudgetAmount) AS BudgetAmount
        FROM erp_dw.FactBudget AS f JOIN erp_dw.DimAccount AS acc ON acc.AccountKey = f.AccountKey
        GROUP BY f.CostCenterKey, f.SchoolKey, f.PeriodDateKey, acc.Fund, acc.[Function]
    )
    SELECT COALESCE(b.CostCenterKey, a.CostCenterKey) AS CostCenterKey, COALESCE(b.SchoolKey, a.SchoolKey) AS SchoolKey,
           COALESCE(b.PeriodDateKey, a.PeriodDateKey) AS PeriodDateKey, COALESCE(b.Fund, a.Fund) AS Fund,
           COALESCE(b.[Function], a.[Function]) AS [Function],
           ISNULL(b.BudgetAmount, 0) AS BudgetAmount, ISNULL(a.ActualAmount, 0) AS ActualAmount,
           ISNULL(b.BudgetAmount, 0) - ISNULL(a.ActualAmount, 0) AS Variance
    FROM b FULL JOIN a ON a.CostCenterKey = b.CostCenterKey AND a.SchoolKey = b.SchoolKey AND a.PeriodDateKey = b.PeriodDateKey
                      AND a.Fund = b.Fund AND a.[Function] = b.[Function];
GO
/*  FTE and payroll cost per school (or district cost center), month and job family. */
CREATE OR ALTER VIEW erp_dw.vStaffingCost
AS
    WITH s AS (
        SELECT f.CostCenterKey, f.SchoolKey, f.MonthEndDateKey, w.JobFamily, SUM(f.FTE * f.IsActive) AS ActiveFTE,
               SUM(CONVERT(int, f.IsActive)) AS Headcount
        FROM erp_dw.FactStaffing AS f JOIN erp_dw.DimWorker AS w ON w.WorkerKey = f.WorkerKey
        GROUP BY f.CostCenterKey, f.SchoolKey, f.MonthEndDateKey, w.JobFamily
    ), p AS (
        SELECT f.CostCenterKey, f.SchoolKey, (f.PaymentDateKey / 100) * 100 + DAY(EOMONTH(d.[Date])) AS MonthEndDateKey,
               f.JobFamily, SUM(f.Amount) AS PayrollCost
        FROM erp_dw.FactPayroll AS f JOIN dw.DimDate AS d ON d.DateKey = f.PaymentDateKey
        GROUP BY f.CostCenterKey, f.SchoolKey, (f.PaymentDateKey / 100) * 100 + DAY(EOMONTH(d.[Date])), f.JobFamily
    )
    SELECT COALESCE(s.CostCenterKey, p.CostCenterKey) AS CostCenterKey, COALESCE(s.SchoolKey, p.SchoolKey) AS SchoolKey,
           COALESCE(s.MonthEndDateKey, p.MonthEndDateKey) AS MonthEndDateKey, COALESCE(s.JobFamily, p.JobFamily) AS JobFamily,
           ISNULL(s.ActiveFTE, 0) AS ActiveFTE, ISNULL(s.Headcount, 0) AS Headcount, ISNULL(p.PayrollCost, 0) AS PayrollCost
    FROM s FULL JOIN p ON p.CostCenterKey = s.CostCenterKey AND p.SchoolKey = s.SchoolKey
                      AND p.MonthEndDateKey = s.MonthEndDateKey AND p.JobFamily = s.JobFamily;
GO
