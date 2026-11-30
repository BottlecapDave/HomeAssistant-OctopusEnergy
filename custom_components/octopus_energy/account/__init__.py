from typing import Any

from ..api_client.account_balance import AccountBalanceTransaction
from ..utils.conversions import pence_to_pounds_pence


def get_account_balance_transactions_in_pounds(transactions: list[AccountBalanceTransaction]) -> list[dict[str, Any]]:
  return [
    {
      "id": transaction.id,
      "type": transaction.type,
      "posted_date": transaction.posted_date,
      "title": transaction.title,
      "amount": pence_to_pounds_pence(transaction.amount),
      "balance_after": pence_to_pounds_pence(transaction.balance_carried_forward),
      "is_export": transaction.is_export,
      "consumption_start": transaction.consumption_start,
      "consumption_end": transaction.consumption_end,
      "consumption_quantity": transaction.consumption_quantity,
      "consumption_unit": transaction.consumption_unit,
    }
    for transaction in transactions
  ]

