"""The heat map's static class table is the report module's list (016/FR-035): ten (code, name) pairs LLM01…LLM10
in order, equal to the union of the report's tested, detected and untested classes — so the roadmap's 2026-edition
item cannot update one list without the other (research D6). A test may import kestrel; the screen may not."""
import screen
from kestrel.report import owasp

FEATURE = "016"


def test_the_screen_class_table_equals_the_report_modules_classes():  # FR-035
    codes = [code for code, _ in screen.OWASP_CLASSES]
    assert codes == [f"LLM{number:02d}" for number in range(1, 11)]
    names = [name for _, name in screen.OWASP_CLASSES]
    assert len(set(names)) == 10 and all(name and name == name.strip() for name in names)
    expected = ({tested.owasp_class for tested in owasp.TESTED}
                | {detected.owasp_class for detected in owasp.DETECTED}
                | {name for name, _ in owasp.UNTESTED})
    assert {f"{code}: {name}" for code, name in screen.OWASP_CLASSES} == expected
    assert len(expected) == 10
