"""Arcade / family-entertainment-centre layer built on top of Caspra's ledger.

Adds games, play logs, recharge packs, counter recharges and guest profiles. Money
movement always goes through Caspra's ledger (``LedgerService`` or the Device API);
this package only records arcade-specific context around those transactions.
"""
