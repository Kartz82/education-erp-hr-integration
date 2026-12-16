/*
    The data-quality rules (03-etl.md § 5), generated with the staging procs (tools/generate_staging_sql.py).
    Precedence is the order a row is judged in: it is quarantined once, under the first rule it fails.
    Matched on RuleCode, so safe to run more than once.
*/
USE [$(EDW_DB_NAME)];
GO
MERGE erp_dq.[Rule] AS t
USING (VALUES
    ('CC_MISSING_MANDATORY', 'CostCenter', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('CC_TYPE_CAST', 'CostCenter', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('CC_INVALID_TYPE', 'CostCenter', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('CC_UNKNOWN_SCHOOL', 'CostCenter', 'Referential', 'UnknownMember', 8, N'A referenced record has not arrived: loaded with key -1'),
    ('ACC_MISSING_MANDATORY', 'AccountCombination', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('ACC_TYPE_CAST', 'AccountCombination', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('ACC_INVALID_SEGMENT', 'AccountCombination', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('SUP_MISSING_MANDATORY', 'Supplier', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('SUP_TYPE_CAST', 'Supplier', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('SUP_INVALID_TYPE', 'Supplier', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('POS_MISSING_MANDATORY', 'Position', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('POS_TYPE_CAST', 'Position', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('POS_INVALID_FTE', 'Position', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('WKR_MISSING_MANDATORY', 'Worker', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('WKR_TYPE_CAST', 'Worker', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('WKR_MISSING_CROSSWALK', 'Worker', 'Completeness', 'Flag', 9, N'A Teacher-family worker with no SIS_STAFF_ID received'),
    ('XID_MISSING_MANDATORY', 'WorkerExternalIdentifier', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('XID_TYPE_CAST', 'WorkerExternalIdentifier', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('XID_INVALID_TYPE', 'WorkerExternalIdentifier', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('XID_UNKNOWN_TEACHER', 'WorkerExternalIdentifier', 'Referential', 'Reject', 7, N'SIS_STAFF_ID is not an EDW teacher'),
    ('XID_DUPLICATE_TEACHER', 'WorkerExternalIdentifier', 'Uniqueness', 'Reject', 7, N'SIS_STAFF_ID is held by more than one worker'),
    ('ASG_MISSING_MANDATORY', 'Assignment', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('ASG_TYPE_CAST', 'Assignment', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('ASG_INVALID_FTE', 'Assignment', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('ASG_INVALID_STATUS', 'Assignment', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('ASG_UNKNOWN_COST_CENTER', 'Assignment', 'Referential', 'UnknownMember', 8, N'A referenced record has not arrived: loaded with key -1'),
    ('BUD_MISSING_MANDATORY', 'BudgetLine', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('BUD_TYPE_CAST', 'BudgetLine', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('BUD_DATE_OUTSIDE_FY', 'BudgetLine', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('BUD_UNKNOWN_ACCOUNT', 'BudgetLine', 'Referential', 'UnknownMember', 8, N'A referenced record has not arrived: loaded with key -1'),
    ('JNL_MISSING_MANDATORY', 'JournalLine', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('JNL_TYPE_CAST', 'JournalLine', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('JNL_DATE_OUTSIDE_FY', 'JournalLine', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('JNL_DUPLICATE', 'JournalLine', 'Uniqueness', 'Reject', 4, N'Exact copy of an earlier row in the batch'),
    ('JNL_HEADER_REJECTED', 'JournalLine', 'Validity', 'Reject', 5, N'Another line of the same journal or invoice was rejected (ERP-DEC-14)'),
    ('JNL_UNBALANCED', 'JournalLine', 'Validity', 'Reject', 6, N'The journal''s debits don''t equal its credits'),
    ('JNL_UNKNOWN_ACCOUNT', 'JournalLine', 'Referential', 'UnknownMember', 8, N'A referenced record has not arrived: loaded with key -1'),
    ('JNL_LATE_ADJUSTMENT', 'JournalLine', 'Timeliness', 'Flag', 10, N'LastUpdateDate more than 3 days after AccountingDate'),
    ('INV_MISSING_MANDATORY', 'Invoice', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('INV_TYPE_CAST', 'Invoice', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('INV_NEGATIVE_STANDARD', 'Invoice', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('INV_DATE_OUTSIDE_FY', 'Invoice', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('INV_UNKNOWN_SUPPLIER', 'Invoice', 'Referential', 'UnknownMember', 8, N'A referenced record has not arrived: loaded with key -1'),
    ('INL_MISSING_MANDATORY', 'InvoiceLine', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('INL_TYPE_CAST', 'InvoiceLine', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('INL_DUPLICATE', 'InvoiceLine', 'Uniqueness', 'Reject', 4, N'Exact copy of an earlier row in the batch'),
    ('INL_HEADER_REJECTED', 'InvoiceLine', 'Validity', 'Reject', 5, N'Another line of the same journal or invoice was rejected (ERP-DEC-14)'),
    ('INL_UNKNOWN_ACCOUNT', 'InvoiceLine', 'Referential', 'UnknownMember', 8, N'A referenced record has not arrived: loaded with key -1'),
    ('PAY_MISSING_MANDATORY', 'PayrollResult', 'Completeness', 'Reject', 1, N'A mandatory field is blank'),
    ('PAY_TYPE_CAST', 'PayrollResult', 'Validity', 'Reject', 2, N'A date, amount or code does not convert to its type or length'),
    ('PAY_INVALID_EARNING_TYPE', 'PayrollResult', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('PAY_DATE_OUTSIDE_FY', 'PayrollResult', 'Validity', 'Reject', 3, N'A value outside its code list or range'),
    ('PAY_DUPLICATE', 'PayrollResult', 'Uniqueness', 'Reject', 4, N'Exact copy of an earlier row in the batch'),
    ('PAY_UNKNOWN_WORKER', 'PayrollResult', 'Referential', 'UnknownMember', 8, N'A referenced record has not arrived: loaded with key -1')
) AS s (RuleCode, Entity, RuleType, Severity, Precedence, Description)
ON t.RuleCode = s.RuleCode
WHEN MATCHED THEN UPDATE SET t.Entity = s.Entity, t.RuleType = s.RuleType, t.Severity = s.Severity,
    t.Precedence = s.Precedence, t.Description = s.Description
WHEN NOT MATCHED THEN INSERT (RuleCode, Entity, RuleType, Severity, Precedence, Description)
    VALUES (s.RuleCode, s.Entity, s.RuleType, s.Severity, s.Precedence, s.Description);
GO
