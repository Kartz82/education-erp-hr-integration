/*
    erp_stg.InvoiceLine (this batch) with its erp_stg.Invoice header → erp_dw.FactInvoiceLine, MERGEd on
    InvoiceId + LineNumber. A line whose header was rejected never reached erp_stg (ERP-DEC-14).
    The supplier (-1 until it arrives, re-keyed by step 560) comes from the header.
*/
USE [$(EDW_DB_NAME)];
GO
CREATE OR ALTER PROCEDURE erp_dw.usp_LoadFactInvoiceLine
    @BatchID int
AS
BEGIN
    SET NOCOUNT, XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRAN;
        DECLARE @in int = (SELECT COUNT(*) FROM erp_stg.InvoiceLine WHERE BatchID = @BatchID);
        WITH s AS (
            SELECT l.InvoiceId, l.LineNumber, YEAR(i.InvoiceDate) * 10000 + MONTH(i.InvoiceDate) * 100 + DAY(i.InvoiceDate) AS InvoiceDateKey,
                   COALESCE(sp.SupplierKey, -1) AS SupplierKey, COALESCE(a.AccountKey, -1) AS AccountKey, COALESCE(c.CostCenterKey, -1) AS CostCenterKey,
                   CASE WHEN c.CostCenterType = 'School' THEN sk.SchoolKey ELSE -1 END AS SchoolKey,
                   l.CodeCombinationId, i.SupplierNumber, i.InvoiceNumber, i.InvoiceType, l.LineAmount
            FROM erp_stg.InvoiceLine AS l
            JOIN erp_stg.Invoice AS i ON i.InvoiceId = l.InvoiceId
            LEFT JOIN erp_dw.DimSupplier AS sp ON sp.SupplierNumber = i.SupplierNumber AND sp.SupplierKey > 0
            LEFT JOIN erp_dw.DimAccount AS a ON a.CodeCombinationId = l.CodeCombinationId AND a.AccountKey > 0
            LEFT JOIN erp_dw.DimCostCenter AS c ON c.CostCenterCode = a.CostCenterCode AND c.CostCenterKey > 0
            CROSS APPLY erp_dw.fnSchoolKey(c.SchoolID, i.InvoiceDate) AS sk
            WHERE l.BatchID = @BatchID
        )
        MERGE erp_dw.FactInvoiceLine AS t
        USING s ON t.InvoiceId = s.InvoiceId AND t.LineNumber = s.LineNumber
        WHEN MATCHED AND (t.LineAmount <> s.LineAmount OR t.SupplierKey <> s.SupplierKey OR t.AccountKey <> s.AccountKey
                          OR t.CostCenterKey <> s.CostCenterKey OR t.SchoolKey <> s.SchoolKey) THEN UPDATE SET
            t.InvoiceDateKey = s.InvoiceDateKey, t.SupplierKey = s.SupplierKey, t.AccountKey = s.AccountKey, t.CostCenterKey = s.CostCenterKey,
            t.SchoolKey = s.SchoolKey, t.CodeCombinationId = s.CodeCombinationId, t.SupplierNumber = s.SupplierNumber,
            t.InvoiceNumber = s.InvoiceNumber, t.InvoiceType = s.InvoiceType, t.LineAmount = s.LineAmount, t.UpdatedBatchID = @BatchID
        WHEN NOT MATCHED THEN INSERT (InvoiceId, LineNumber, InvoiceDateKey, SupplierKey, AccountKey, CostCenterKey, SchoolKey,
                                      CodeCombinationId, SupplierNumber, InvoiceNumber, InvoiceType, LineAmount, InsertedBatchID)
            VALUES (s.InvoiceId, s.LineNumber, s.InvoiceDateKey, s.SupplierKey, s.AccountKey, s.CostCenterKey, s.SchoolKey,
                    s.CodeCombinationId, s.SupplierNumber, s.InvoiceNumber, s.InvoiceType, s.LineAmount, @BatchID);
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
