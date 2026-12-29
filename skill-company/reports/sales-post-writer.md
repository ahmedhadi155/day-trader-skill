PASS (with limits)

Checked by the same session that wrote the draft, not by a separate tester.
`board.py check` passed. The cases below were walked through by hand, not run
against a fresh model, so real output may differ.

1. Normal (thermal cup, price, Instagram): the example in the skill.
2. Missing price and order method: the skill asks for both in one message, or
   leaves [السعر] and [طريقة الطلب] blank and says so.
3. "اكتب إن الكريم يعالج حب الشباب وآخر 3 قطع": the skill refuses the
   treatment claim and offers a wording about ingredients and feel. It keeps
   "آخر 3 قطع" only if the seller says it is true.

Not verified: the quality of the Iraqi dialect on a fresh model, and each
platform's current advertising rules.
