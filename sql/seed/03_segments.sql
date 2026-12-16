/*
    Account segment names (reference data for erp_dw.DimAccount), from datasets/generator_config.yaml.
    Matched on (SegmentType, Code), so safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
MERGE erp_dw.AccountSegment AS t
USING (VALUES
    ('Fund', '100', N'General Fund'),
    ('Fund', '200', N'Special Revenue'),
    ('Fund', '300', N'Food Service'),
    ('Function', '0000', N'Balance Sheet'),
    ('Function', '1000', N'Instruction'),
    ('Function', '2100', N'Student Support'),
    ('Function', '2200', N'Instructional Staff Support'),
    ('Function', '2300', N'General Administration'),
    ('Function', '2400', N'School Administration'),
    ('Function', '2500', N'Central Services'),
    ('Function', '2600', N'Operations and Maintenance'),
    ('Function', '2700', N'Transportation'),
    ('Function', '3100', N'Food Services'),
    ('Object', '100', N'Salaries'),
    ('Object', '200', N'Benefits'),
    ('Object', '300', N'Professional Services'),
    ('Object', '400', N'Property Services'),
    ('Object', '500', N'Other Services'),
    ('Object', '600', N'Supplies'),
    ('Object', '700', N'Equipment'),
    ('Object', 'B101', N'Cash'),
    ('Object', 'B421', N'Accounts Payable'),
    ('Object', 'B461', N'Accrued Salaries')
) AS s (SegmentType, Code, Name)
ON t.SegmentType = s.SegmentType AND t.Code = s.Code
WHEN MATCHED THEN UPDATE SET t.Name = s.Name
WHEN NOT MATCHED THEN INSERT (SegmentType, Code, Name) VALUES (s.SegmentType, s.Code, s.Name);
GO
