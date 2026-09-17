# ADR-0001: Modular monolith with ports and adapters

- Status: Accepted
- Date: 2026-09-17

## Decision

Build one modular Python application. Pure domain/application logic consumes abstract ports; data, exchange, clock, storage, backtest, and UI implementations are adapters. Enforce dependency direction toward domain contracts.

This provides mode parity and testability without microservices, brokers, tenant isolation, or public APIs.
