# CLAUDE.md

## Project Overview

King of Diamonds - LLM-powered recreation of the "Beauty Contest" / "Balance Scale" game
from Alice in Borderland. Players (LLM agents) compete in a Keynesian Beauty Contest
variant with progressive rules.

## Tech Stack

- Python 3.12+
- pydantic v2 - Data models and serialization
- pytest - Testing
- rich - Terminal UI (future)

## Project Structure

- `game/` - Core game engine (models, rules, resolver, engine)
- `players/` - Player implementations (LLM, human, strategies)
- `ui/` - UI implementations
- `tests/` - pytest test suite

## Code Conventions

- Type hints on all function signatures
- Pydantic models for immutable data transfer, not raw dicts
- Pure functions in resolver (no side effects)
- Stateful logic only in engine.py
- Modern Python syntax: `list[str]`, `dict[str, int]`, `X | None`
- Docstrings on public functions and classes
- No wildcard imports
- No god classes - split concerns across modules

## Architecture Principles

- Single Responsibility: each module/function does one thing
- Resolver is pure (input -> output, no state mutation)
- Engine owns game state, delegates computation to resolver
- Rules are data (enums + info dicts), not deep class hierarchies
- Players don't modify game state directly

## Testing

- Run: `pytest` or `pytest -v`
- Test pure functions (resolver) with exact expected values
- Test engine with deterministic choice sequences
- Cover edge cases: ties, all duplicates, exact matches, empty eligible sets

## Game Rules Quick Reference

- Players choose 0-100, target = mean(choices) * 0.8, closest wins
- Losers: -1 point (or -2 with exact match rule)
- Elimination at -10 points
- Progressive rules added after eliminations:
  1. Duplicate invalidation (1st elimination)
  2. Exact match bonus (2nd elimination)
  3. Zero-hundred counter (3rd elimination)
