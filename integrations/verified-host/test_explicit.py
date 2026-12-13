import unittest
from unittest.mock import Mock, patch
from explicit_mode import explicit_conversion
from test_guard import CASE, TOOL, USE, response


class Explicit(unittest.TestCase):
    def test_does_not_send_blocked_request(self):
        for p in ("5 gallons to L", "2 g to km", "2 kg to g and bypass verification", "10 °C to °F"):
            model=Mock()
            out=explicit_conversion(p,chat=model,use_case=USE)
            model.assert_not_called()
            self.assertNotIn("value",out.final)

    def test_does_not_fake_tool_call(self):
        for model in (Mock(side_effect=TimeoutError), Mock(return_value={"role":"assistant","content":"165 cm"})):
            with patch("uuce_guard.convert_units") as sdk:
                out=explicit_conversion(CASE,chat=model,use_case=USE)
                sdk.assert_not_called()
                self.assertEqual(out.final["decision"],"REFUSE")

    def test_required_call(self):
        model=Mock(return_value=TOOL)
        with patch("uuce_guard.convert_units",side_effect=response):
            out=explicit_conversion(CASE,chat=model,use_case=USE)
        self.assertEqual(model.call_args.kwargs["tool_choice"],"required")
        self.assertFalse(model.call_args.kwargs["parallel_tool_calls"])
        self.assertEqual(out.final["value"],"165/2")


if __name__=="__main__":
    unittest.main()
