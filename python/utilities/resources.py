"""The twelve API resources (01-sources.md § 3): one definition, used by the generator, the mock API,
the loaders and the tests.

Every resource has a numeric source Id first (ERP-DEC-16). Versions of one record share its Id; planted
defects never change the Id or LastUpdateDate, so a quarantined row can always be traced to the manifest.
"""
from __future__ import annotations

from dataclasses import dataclass

FIN = "/fscmRestApi/resources/11.13.18.05/"
HCM = "/hcmRestApi/resources/11.13.18.05/"


@dataclass(frozen=True)
class Resource:
    name: str            # API resource name, also the store file name
    prefix: str          # FIN or HCM path prefix
    entity: str          # erp_raw.<entity>, erp_stg.<entity>, and the Entity in erp_dq
    code: str            # rule prefix, e.g. JNL
    order: int           # extract step order in erp_etl.Step
    fields: tuple[str, ...]

    @property
    def id_field(self) -> str:
        return self.fields[0]

    @property
    def path(self) -> str:
        return self.prefix + self.name

    @property
    def step(self) -> str:
        return "Extract" + self.name[0].upper() + self.name[1:]


RESOURCES: dict[str, Resource] = {r.name: r for r in [
    Resource("costCenters", FIN, "CostCenter", "CC", 10,
             ("CostCenterId", "CostCenterCode", "CostCenterName", "CostCenterType", "SchoolID", "EnabledFlag",
              "LastUpdateDate")),
    Resource("accountCombinations", FIN, "AccountCombination", "ACC", 20,
             ("CodeCombinationId", "Fund", "Function", "Object", "CostCenterCode", "AccountType", "EnabledFlag",
              "LastUpdateDate")),
    Resource("suppliers", FIN, "Supplier", "SUP", 30,
             ("SupplierId", "SupplierNumber", "SupplierName", "SupplierType", "EnabledFlag", "LastUpdateDate")),
    Resource("positions", HCM, "Position", "POS", 40,
             ("PositionId", "PositionCode", "JobCode", "JobTitle", "JobFamily", "CostCenterCode", "BudgetedFTE",
              "LastUpdateDate")),
    Resource("workers", HCM, "Worker", "WKR", 50,
             ("PersonId", "PersonNumber", "FirstName", "LastName", "HireDate", "TerminationDate", "LastUpdateDate")),
    Resource("workerExternalIdentifiers", HCM, "WorkerExternalIdentifier", "XID", 60,
             ("ExternalIdentifierId", "PersonNumber", "IdentifierType", "IdentifierValue", "LastUpdateDate")),
    Resource("assignments", HCM, "Assignment", "ASG", 70,
             ("AssignmentRecordId", "AssignmentNumber", "PersonNumber", "PositionCode", "CostCenterCode", "FTE",
              "AssignmentStatus", "SalaryAmount", "EffectiveStartDate", "EffectiveEndDate", "LastUpdateDate")),
    Resource("budgetLines", FIN, "BudgetLine", "BUD", 80,
             ("BudgetLineId", "FiscalYear", "PeriodName", "CodeCombinationId", "BudgetAmount", "LastUpdateDate")),
    Resource("journalLines", FIN, "JournalLine", "JNL", 90,
             ("JeLineId", "JeHeaderId", "JournalSource", "AccountingDate", "PeriodName", "CodeCombinationId",
              "EnteredDr", "EnteredCr", "LineDescription", "LastUpdateDate")),
    Resource("invoices", FIN, "Invoice", "INV", 100,
             ("InvoiceId", "InvoiceNumber", "SupplierNumber", "InvoiceDate", "InvoiceAmount", "InvoiceType",
              "LastUpdateDate")),
    Resource("invoiceLines", FIN, "InvoiceLine", "INL", 110,
             ("InvoiceLineId", "InvoiceId", "LineNumber", "CodeCombinationId", "LineAmount", "LastUpdateDate")),
    Resource("payrollResults", HCM, "PayrollResult", "PAY", 120,
             ("ResultId", "PersonNumber", "AssignmentNumber", "PayPeriodEndDate", "PaymentDate", "EarningType",
              "Amount", "CodeCombinationId", "LastUpdateDate")),
]}

BY_ENTITY = {r.entity: r for r in RESOURCES.values()}
BY_STEP = {r.step: r for r in RESOURCES.values()}
