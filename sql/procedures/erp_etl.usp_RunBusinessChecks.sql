/*
    Step 620 (03-etl.md § 6, ERP-DEC-13). Business checks into erp_etl.BusinessCheck:
      JOURNAL_BALANCE  every journal in FactGLLine has debits = credits. Unbalanced journals were rejected in
                       staging, so a failure is a pipeline bug and fails the batch.
      PAYROLL_GL_TIE   per payment date and cost center: GL payroll expense (Payroll journals, expense accounts)
                       against accepted pay results. Pass when equal; Explained when the difference is exactly
                       the pay results held in quarantine (duplicates excluded); otherwise Fail. Reported, not
                       batch-failing: payroll and the GL disagreeing is for finance to fix.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_etl.usp_RunBusinessChecks
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DELETE erp_etl.BusinessCheck WHERE BatchID = @BatchID;
        DECLARE @asof date = (SELECT AsOfDate FROM erp_etl.BatchRun WHERE BatchID = @BatchID);

        INSERT erp_etl.BusinessCheck (BatchID, CheckCode, ScopeKey, ExpectedAmount, ActualAmount, Difference, Status)
        SELECT @BatchID, 'JOURNAL_BALANCE', JeHeaderId, SUM(DebitAmount), SUM(CreditAmount), SUM(DebitAmount) - SUM(CreditAmount), 'Fail'
        FROM erp_dw.FactGLLine GROUP BY JeHeaderId HAVING SUM(DebitAmount) <> SUM(CreditAmount);
        IF @@ROWCOUNT = 0
            INSERT erp_etl.BusinessCheck (BatchID, CheckCode, ScopeKey, ExpectedAmount, ActualAmount, Difference, Status)
            SELECT @BatchID, 'JOURNAL_BALANCE', 'ALL', SUM(DebitAmount), SUM(CreditAmount), 0, 'Pass' FROM erp_dw.FactGLLine;

        WITH gl AS (
            SELECT DATEFROMPARTS(f.AccountingDateKey / 10000, f.AccountingDateKey / 100 % 100, f.AccountingDateKey % 100) AS PayDate,
                   a.CostCenterCode, SUM(f.NetAmount) AS Amount
            FROM erp_dw.FactGLLine AS f JOIN erp_dw.DimAccount AS a ON a.AccountKey = f.AccountKey
            WHERE f.JournalSource = 'Payroll' AND a.AccountType = 'Expense'
            GROUP BY f.AccountingDateKey, a.CostCenterCode
        ), pay AS (
            SELECT r.PaymentDate AS PayDate, a.CostCenterCode, SUM(r.Amount) AS Amount
            FROM erp_stg.PayrollResult AS r JOIN erp_stg.AccountCombination AS a ON a.CodeCombinationId = r.CodeCombinationId
            GROUP BY r.PaymentDate, a.CostCenterCode
        ), held AS (
            SELECT TRY_CONVERT(date, JSON_VALUE(q.PayloadJson, '$.PaymentDate'), 23) AS PayDate, a.CostCenterCode, SUM(q.Amount) AS Amount
            FROM erp_dq.Quarantine AS q
            JOIN erp_stg.AccountCombination AS a ON a.CodeCombinationId = JSON_VALUE(q.PayloadJson, '$.CodeCombinationId')
            WHERE q.Entity = 'PayrollResult' AND q.Disposition = 'Rejected' AND q.RuleCode <> 'PAY_DUPLICATE'
            GROUP BY TRY_CONVERT(date, JSON_VALUE(q.PayloadJson, '$.PaymentDate'), 23), a.CostCenterCode
        ), pairs AS (
            SELECT PayDate, CostCenterCode FROM gl UNION SELECT PayDate, CostCenterCode FROM pay
        )
        INSERT erp_etl.BusinessCheck (BatchID, CheckCode, ScopeKey, ExpectedAmount, ActualAmount, QuarantinedAmount, Difference, Status)
        SELECT @BatchID, 'PAYROLL_GL_TIE', CONCAT(CONVERT(char(10), p.PayDate, 23), '|', p.CostCenterCode),
               ISNULL(g.Amount, 0), ISNULL(y.Amount, 0), ISNULL(h.Amount, 0), ISNULL(g.Amount, 0) - ISNULL(y.Amount, 0),
               CASE WHEN ISNULL(g.Amount, 0) = ISNULL(y.Amount, 0) THEN 'Pass'
                    WHEN ISNULL(g.Amount, 0) - ISNULL(y.Amount, 0) = ISNULL(h.Amount, 0) THEN 'Explained'
                    ELSE 'Fail' END
        FROM pairs AS p
        LEFT JOIN gl AS g ON g.PayDate = p.PayDate AND g.CostCenterCode = p.CostCenterCode
        LEFT JOIN pay AS y ON y.PayDate = p.PayDate AND y.CostCenterCode = p.CostCenterCode
        LEFT JOIN held AS h ON h.PayDate = p.PayDate AND h.CostCenterCode = p.CostCenterCode
        WHERE p.PayDate <= @asof;

        DECLARE @broken int = (SELECT COUNT(*) FROM erp_etl.BusinessCheck WHERE BatchID = @BatchID AND CheckCode = 'JOURNAL_BALANCE' AND Status = 'Fail');
        COMMIT;
        IF @broken > 0
        BEGIN
            DECLARE @msg nvarchar(400) = CONCAT(N'JOURNAL_BALANCE failed for ', @broken, N' journals in batch ', @BatchID, N'.');
            THROW 50310, @msg, 1;
        END;
        SELECT (SELECT COUNT(*) FROM erp_etl.BusinessCheck WHERE BatchID = @BatchID) AS RowsIn,
               (SELECT COUNT(*) FROM erp_etl.BusinessCheck WHERE BatchID = @BatchID AND Status <> 'Fail') AS RowsOut,
               (SELECT COUNT(*) FROM erp_etl.BusinessCheck WHERE BatchID = @BatchID AND Status = 'Fail') AS RowsRejected;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        THROW;
    END CATCH;
END;
GO
