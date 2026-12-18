# ADR-0007: alerts at USD 50 / 80 / 100. The account also runs other projects, so the budget only
# counts resources tagged project=gtmlab. That tag must be activated as a cost allocation tag
# (scripts/activate-cost-tag.sh does it, not bootstrap-state.sh; AWS takes up to 24 h to start filtering by it).

resource "aws_budgets_budget" "gtmlab" {
  count        = var.budget_email == "" ? 0 : 1
  name         = "gtmlab-usd-100"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_limit_usd)
  limit_unit   = "USD"
  time_unit    = "ANNUALLY"

  cost_filter {
    name   = "TagKeyValue"
    values = ["user:project$gtmlab"]
  }

  dynamic "notification" {
    for_each = [50, 80, 100]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "ABSOLUTE_VALUE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.budget_email]
    }
  }
}
