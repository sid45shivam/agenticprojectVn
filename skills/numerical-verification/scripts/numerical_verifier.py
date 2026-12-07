"""
Deterministic numerical verification (no LLM involved).

`verify_eoq` is the original single-value check and keeps its signature.
`verify_eoq_chain` verifies the full Question-2 chain (EOQ, annual ordering
cost, annual holding cost, total relevant cost) against the true values AND
against the student's own order quantity, so that carry-forward (consequential)
errors can be told apart from independent errors.
"""
import math

# EOQ is compared in absolute units; money values use a relative tolerance so a
# student who rounds Q to a whole number (707 instead of 707.107) still passes.
EOQ_ABS_TOLERANCE = 1.0
COST_REL_TOLERANCE = 0.005  # 0.5%


def eoq(demand, ordering_cost, holding_cost):
    """EOQ = sqrt(2DS/H)."""
    return math.sqrt((2 * demand * ordering_cost) / holding_cost)


def annual_ordering_cost(demand, q, ordering_cost):
    """(D / Q) * S"""
    return (demand / q) * ordering_cost


def annual_holding_cost(q, holding_cost):
    """(Q / 2) * H"""
    return (q / 2) * holding_cost


def verify_eoq(demand, ordering_cost, holding_cost, student_eoq):
    """
    Verify EOQ using:
        EOQ = sqrt(2DS/H)
    """

    expected_eoq = eoq(demand, ordering_cost, holding_cost)

    difference = abs(student_eoq - expected_eoq)

    status = "PASS" if difference <= EOQ_ABS_TOLERANCE else "FAIL"

    return {
        "formula": "sqrt(2DS/H)",
        "expected_eoq": round(expected_eoq, 2),
        "student_eoq": round(student_eoq, 2),
        "difference": round(difference, 2),
        "status": status
    }


def _close(a, b, rel=COST_REL_TOLERANCE):
    if a is None or b is None:
        return False
    return abs(a - b) <= rel * max(abs(b), 1.0)


def _item(label, student, expected, consistent_with_student_q):
    """One verification line. `status` is vs. the TRUE value; `carry_forward_ok`
    says whether the value is arithmetically right for the student's own Q."""
    if student is None:
        return {
            "item": label, "student": None, "expected": round(expected, 2),
            "difference": None, "status": "MISSING", "carry_forward_ok": False,
        }
    return {
        "item": label,
        "student": round(student, 2),
        "expected": round(expected, 2),
        "difference": round(student - expected, 2),
        "status": "PASS" if _close(student, expected) else "FAIL",
        "carry_forward_ok": bool(consistent_with_student_q),
    }


def verify_eoq_chain(
    demand, ordering_cost, holding_cost,
    student_eoq=None, student_ordering=None, student_holding=None, student_total=None,
):
    """
    Verify the whole EOQ answer chain. Any student value may be None (not found
    in the submission); it is then reported as MISSING rather than guessed.
    """
    true_q = eoq(demand, ordering_cost, holding_cost)
    true_ordering = annual_ordering_cost(demand, true_q, ordering_cost)
    true_holding = annual_holding_cost(true_q, holding_cost)
    true_total = true_ordering + true_holding

    # Values the student *should* have produced from their own (possibly wrong) Q.
    if student_eoq:
        own_ordering = annual_ordering_cost(demand, student_eoq, ordering_cost)
        own_holding = annual_holding_cost(student_eoq, holding_cost)
    else:
        own_ordering = own_holding = None

    # The total is consistent if it equals the sum of the student's own two costs.
    own_sum = (
        student_ordering + student_holding
        if student_ordering is not None and student_holding is not None else None
    )

    eoq_line = verify_eoq(demand, ordering_cost, holding_cost, student_eoq) if student_eoq else {
        "formula": "sqrt(2DS/H)", "expected_eoq": round(true_q, 2),
        "student_eoq": None, "difference": None, "status": "MISSING",
    }

    items = [
        _item("Annual Ordering Cost", student_ordering, true_ordering, _close(student_ordering, own_ordering)),
        _item("Annual Holding Cost", student_holding, true_holding, _close(student_holding, own_holding)),
        _item("Total Relevant Inventory Cost", student_total, true_total, _close(student_total, own_sum)),
    ]

    statuses = [eoq_line["status"]] + [i["status"] for i in items]
    overall = "PASS" if all(s == "PASS" for s in statuses) else (
        "INCOMPLETE" if "MISSING" in statuses and "FAIL" not in statuses else "FAIL"
    )

    return {
        "formula": "sqrt(2DS/H)",
        "inputs": {"D": demand, "S": ordering_cost, "H": holding_cost},
        "true_values": {
            "eoq": round(true_q, 2),
            "annual_ordering_cost": round(true_ordering, 2),
            "annual_holding_cost": round(true_holding, 2),
            "total_relevant_cost": round(true_total, 2),
        },
        "eoq": eoq_line,
        "items": items,
        "status": overall,
    }


if __name__ == "__main__":
    # Demo using Student B's answer
    print(verify_eoq(demand=10000, ordering_cost=500, holding_cost=20, student_eoq=500))
    print(verify_eoq_chain(10000, 500, 20, 500, 10000, 5000, 15000))
