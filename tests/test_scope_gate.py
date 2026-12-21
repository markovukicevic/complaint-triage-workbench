import unittest

from scope_gate import ScopeStatus, assess_consumer_finance_scope


class ScopeGateTests(unittest.TestCase):
    def test_credit_card_complaint_is_in_scope(self):
        result = assess_consumer_finance_scope("My credit card payment was returned and I was charged a fee.")
        self.assertEqual(result.status, ScopeStatus.IN_SCOPE)
        self.assertIn("card", result.matched_financial_markers)

    def test_bank_account_fee_is_in_scope_even_without_a_card(self):
        result = assess_consumer_finance_scope("My bank account was charged an overdraft fee.")
        self.assertEqual(result.status, ScopeStatus.IN_SCOPE)
        self.assertIn("bank", result.matched_financial_markers)

    def test_cat_theft_is_rejected_without_financial_context(self):
        result = assess_consumer_finance_scope("My cat was stolen.")
        self.assertEqual(result.status, ScopeStatus.OUT_OF_SCOPE)
        self.assertEqual(result.matched_unrelated_markers, ("cat",))

    def test_car_theft_is_rejected_without_matching_card(self):
        result = assess_consumer_finance_scope("My car was stolen.")
        self.assertEqual(result.status, ScopeStatus.OUT_OF_SCOPE)
        self.assertEqual(result.matched_unrelated_markers, ("car",))

    def test_financial_context_wins_over_an_unrelated_word(self):
        result = assess_consumer_finance_scope("My credit card was used to pay for a car rental without my consent.")
        self.assertEqual(result.status, ScopeStatus.IN_SCOPE)
        self.assertIn("car", result.matched_unrelated_markers)

    def test_missing_context_requests_clarification(self):
        result = assess_consumer_finance_scope("Please help me with this problem.")
        self.assertEqual(result.status, ScopeStatus.NEEDS_CONTEXT)
