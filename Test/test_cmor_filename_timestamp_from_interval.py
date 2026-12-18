import json
import os
import unittest

import cmor
import numpy

import base_CMIP6_CV

CMIP7_TABLES_PATH = "cmip7-cmor-tables/tables"
CV_PATH = "cmip7-cmor-tables/tables-cvs/cmor-cvs.json"

USER_INPUT = {
    "_AXIS_ENTRY_FILE": "CMIP7_coordinate.json",
    "_FORMULA_VAR_FILE": "CMIP7_formula_terms.json",
    "_cmip7_option": 1,
    "_controlled_vocabulary_file": CV_PATH,
    "activity_id": "CMIP",
    "calendar": "360_day",
    "cv_version": "6.2.19.0",
    "experiment_id": "amip",
    "forcing_index": "f3",
    "grid_label": "g010",
    "initialization_index": "i1",
    "institution_id": "CCCma",
    "license_id": "CC-BY-4.0",
    "nominal_resolution": "100 km",
    "outpath": ".",
    "physics_index": "p1",
    "realization_index": "r9",
    "source_id": "ACCESS-ESM1-6",
    "frequency": "mon",
    "region": "glb",
}


class TestFilenameTimestampFromInterval(base_CMIP6_CV.BaseCVsTest):
    """
    Frequencies whose names are not recognized by CMOR (i.e. they don't
    contain "yr", "dec", "mon", "day", "hr", "subhr", or "fx") should have
    the filename timestamp format determined by the frequency's
    approx_interval value defined in the CV.
    """

    def setUp(self):
        super().setUp()
        self.input_path = None
        self.cv_path = None
        self.filepath = None

    def tearDown(self):
        for path in (self.input_path, self.cv_path, self.filepath):
            if path is not None and os.path.exists(path):
                os.remove(path)
        return super().tearDown()

    def setup_dataset(self, test_name, frequency, frequency_entry):
        """
        Create a CV containing a new frequency entry and a dataset
        input file that uses that frequency.
        """
        self.cv_path = f"Test/CMIP7_CV_{test_name}.json"
        self.input_path = f"Test/input_{test_name}.json"

        cmor.setup(inpath=CMIP7_TABLES_PATH,
                   netcdf_file_action=cmor.CMOR_REPLACE,
                   logfile=self.tmpfile)

        with open(CV_PATH, "r") as cv_infile:
            cv = json.load(cv_infile)
        cv["CV"]["frequency"][frequency] = frequency_entry
        with open(self.cv_path, "w") as cv_outfile:
            json.dump(cv, cv_outfile, sort_keys=True, indent=4)

        user_input = USER_INPUT.copy()
        user_input["frequency"] = frequency
        user_input["_controlled_vocabulary_file"] = self.cv_path
        with open(self.input_path, "w") as input_file:
            json.dump(user_input, input_file, sort_keys=True, indent=4)

        error_flag = cmor.dataset_json(self.input_path)
        if error_flag:
            raise RuntimeError("CMOR dataset_json call failed")

    def write_variable(self, time, time_bnds):
        """Write 'tos' with the given time values and return its var ID."""
        lat = numpy.array([10, 20, 30])
        lat_bnds = numpy.array([5, 15, 25, 35])
        lon = numpy.array([0, 90, 180, 270])
        lon_bnds = numpy.array([-45, 45, 135, 225, 315])
        tos = numpy.full((len(time), len(lat), len(lon)), 27.0)

        cmor.load_table("CMIP7_ocean.json")
        cmorlat = cmor.axis("latitude",
                            coord_vals=lat,
                            cell_bounds=lat_bnds,
                            units="degrees_north")
        cmorlon = cmor.axis("longitude",
                            coord_vals=lon,
                            cell_bounds=lon_bnds,
                            units="degrees_east")
        cmortime = cmor.axis("time",
                             coord_vals=time,
                             cell_bounds=time_bnds,
                             units="days since 2018")
        cmortos = cmor.variable("tos_tavg-u-hxy-sea", "degC",
                                [cmortime, cmorlat, cmorlon])
        self.assertEqual(cmor.write(cmortos, tos), 0)
        return cmortos

    def test_seasonal_frequency_uses_monthly_timestamp(self):
        """
        'seas' has an approx_interval of 90 days, which is at least 30 days
        but less than 365 days, so the timestamp should be YYYYMM.
        """
        self.setup_dataset(
            "seas_frequency_timestamp",
            "seas",
            {
                "approx_interval": 90.0,
                "approx_interval_error": 0.2,
                "approx_interval_warning": 0.1,
                "description": "season",
            })

        # Four seasons in a 360-day calendar
        time = numpy.array([45., 135., 225., 315.])
        time_bnds = numpy.array([0., 90., 180., 270., 360.])
        cmortos = self.write_variable(time, time_bnds)

        self.filepath = cmor.close(cmortos, file_name=True)

        # The timestamp is built from the first and last time values
        # (day 45 -> 2018-02-16, day 315 -> 2018-11-16 in a 360-day calendar)
        filename = os.path.basename(self.filepath)
        self.assertEqual(
            filename,
            "tos_tavg-u-hxy-sea_seas_glb_g010_ACCESS-ESM1-6_amip_r9i1p1f3_"
            "201802-201811.nc")

    def test_invalid_interval_raises_error(self):
        """
        A negative approx_interval is invalid, so CMOR should be unable to
        determine the timestamp format and fail when closing the file.
        """
        self.setup_dataset(
            "invalid_interval_timestamp",
            "badfreq",
            {
                "approx_interval": -90.0,
                "approx_interval_error": 0.2,
                "approx_interval_warning": 0.1,
                "description": "frequency with an invalid interval",
            })

        time = numpy.array([45., 135.])
        time_bnds = numpy.array([0., 90., 180.])
        cmortos = self.write_variable(time, time_bnds)

        with self.assertRaises(cmor.CMORError):
            cmor.close(cmortos, file_name=True)

        self.assertCV("Cannot find frequency badfreq. "
                      "Closing variable tos (table: ocean)",
                      "Error: ")


if __name__ == '__main__':
    unittest.main()
