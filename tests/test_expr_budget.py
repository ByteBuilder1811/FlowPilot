"""RT-003: str.replace / str.join could amplify past the 10,000-char multiplication cap (3 MB from a 51-char expression; chained replaces multiply)."""
import pytest

from backend.workflows.expr import ExprError, evaluate


@pytest.mark.parametrize("expr", [
    "len(('a' * 10000).replace('a', 'b' * 300)) > 100000",                                        # the finding: 3 MB from 51 chars
    "len(('a' * 10000).replace('a', 'b' * 100).replace('b', 'c' * 100)) > 0",                    # chained: would be ~100 MB (denied before allocating)
    "len(('a' * 10000).replace('', 'b' * 300)) > 0",                                              # empty pattern inserts between every char
])
def test_amplifying_replace_is_refused(expr):
    with pytest.raises(ExprError, match="work budget"):
        evaluate(expr, {})


def test_join_amplification_is_refused():
    with pytest.raises(ExprError, match="work budget"):
        evaluate("len(('x' * 9000).join(['a'] * 5000)) > 0", {})


def test_legitimate_large_inputs_still_work():
    text = "word " * 40_000  # 200 KB, below the 256 KB input cap
    assert len(evaluate("input.t.replace('word', 'w')", {"input": {"t": text}})) == 80_000
    assert len(evaluate("input.t.upper().replace('WORD', 'w')", {"input": {"t": text}})) == 80_000
    assert evaluate("'-'.join(['x'] * 100).count('x')", {}) == 100


def test_budget_is_per_evaluation_not_global():
    for _ in range(5):  # five 1.2 MB replaces in separate evaluations are each fine
        assert evaluate("len(('a' * 10000).replace('a', 'b' * 120)) > 0", {}) is True
