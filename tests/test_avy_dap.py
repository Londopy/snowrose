import numpy as np
import pytest

from socal_snow.avy import dap
from tests.dapserver import Server

# an answer from thredds.met.no, 2026-12-15: 3 hours of a 2 by 3 window of NORA3's 2 m temperature,
# with the values the server gives for the same window as text
RECORDED = (
    b"Dataset {\n    Structure {\n        Float32 air_temperature_2m[time = 3][height1 = 1][y = 2][x = 3];\n"
    b"    } air_temperature_2m;\n} nora3_subset_atmos/atm_hourly_v2/arome3km_1hr_202001.nc;\n\nData:\n"
    + bytes.fromhex(
        "0000001200000012438c3530438c3410438c2d50438c3390438c2c50438c2250438c6401438c6241438c5ee1438c66c1"
        "438c6361438c5dc1438c6af8438c65f8438c65f8438c64d8438c6458438c6af8"
    )
)
AS_TEXT = [
    [[280.41553, 280.40674, 280.354], [280.40283, 280.3462, 280.26807]],
    [[280.78128, 280.7676, 280.74124], [280.80276, 280.7764, 280.73245]],
    [[280.8357, 280.79663, 280.79663], [280.78784, 280.78394, 280.8357]],
]
WINDOW = {"air_temperature_2m": ((0, 2), 0, (700, 701), (400, 402))}


class Says:
    def __init__(self, body):
        self.body, self.asked = body, []

    def get(self, url):
        self.asked.append(url)
        return self.body


def test_a_recorded_answer_reads_as_the_numbers_the_server_prints():
    http = Says(RECORDED)
    got = dap.read(http, "https://example.com/f.nc", WINDOW)["air_temperature_2m"]
    np.testing.assert_allclose(got[:, 0], AS_TEXT, atol=1e-4)
    assert http.asked == [
        "https://example.com/f.nc.dods?air_temperature_2m.air_temperature_2m%5B0:1:2%5D%5B0:1:0%5D%5B700:1:701%5D%5B400:1:402%5D"
    ]


@pytest.mark.parametrize("body, why", [
    (RECORDED[:-4], "cut short"),
    (RECORDED + b"\0\0\0\0", "bytes"),
    (b'Error {\n    code = 3;\n    message = "no such place";\n};\n', "no such place"),
    (b"<html>down for maintenance</html>", "maintenance"),
    (RECORDED.replace(b"time = 3", b"time = 2"), "shape"),
    (RECORDED.replace(b"\x00\x00\x00\x12\x00\x00\x00\x12", b"\x00\x00\x00\x12\x00\x00\x00\x11"), "garbled"),
])
def test_anything_but_the_whole_answer_is_refused(body, why):
    with pytest.raises(OSError, match=why):
        dap.read(Says(body), "https://example.com/f.nc", WINDOW)


def test_several_variables_come_back_by_name_and_16_bit_ones_whole():
    speed = np.arange(24).reshape(2, 3, 4) - 5
    http = Server({"f": {"speed": ("Int16", speed, {}), "time": ("Float64", np.arange(9) * 3600.0, {})}})
    got = dap.read(http, "f", {"time": ((2, 4),), "speed": ((0, 1), 1, (1, 3))}, plain=("time",))
    assert got["time"].tolist() == [7200, 10800, 14400]
    np.testing.assert_array_equal(got["speed"], speed[0:2, 1:2, 1:4])
    assert "?time%5B2:1:4%5D,speed.speed%5B" in http.asked[0]


def test_packed_values_are_scaled_and_the_missing_ones_blank():
    http = Server({"f": {"speed": ("Int16", [0], {"_FillValue": -32767, "scale_factor": 0.01, "add_offset": 1.5}), "t": ("Float32", [0], {})}})
    packing = dap.packing(http, "f", ["speed", "t"])
    np.testing.assert_allclose(dap.unpack(np.array([1870.0, -32767.0]), *packing["speed"]), [20.2, np.nan])
    assert dap.unpack(np.array([271.5]), *packing["t"]) == [271.5]


def test_a_missing_value_kept_in_32_bits_is_still_seen():
    assert np.isnan(dap.unpack(np.array([np.float32(9.96921e36)], float), 1, 0, 9.96921e36))


def test_a_file_without_the_variable_is_refused():
    with pytest.raises(OSError, match="no wind"):
        dap.packing(Server({"f": {"t": ("Float32", [0], {})}}), "f", ["wind"])


def test_a_variable_with_no_fill_value_keeps_its_zeros():
    packing = dap.packing(Server({"f": {"p": ("Float32", [0], {})}}), "f", ["p"])["p"]
    assert dap.unpack(np.array([0.0, 1.0]), *packing).tolist() == [0.0, 1.0]
