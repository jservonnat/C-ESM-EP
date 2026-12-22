# ------------------------------------------------------------------------------------------------------ \
# --                                                                                                    - \
# --      Scientific diagnostics for the                                                                 - \
# --          CliMAF Earth System Model Evaluation Platform                                               - |
# --      diagnostics_PolarSeas.py                                                                        - |
# --        ==> add html code to 'index' (initialized with 'header')                                      - |
# --            using the CliMAF html toolbox (start_line, cell, close_table... )                         - |
# --            to create the Polar Seas atlas page                                                       - |
# --                                                                                                      - |
# --      Time series of sea ice extent (sic) and sea ice volume (sit) computed as an                     - |
# --      area-weighted sum over each Arctic and/or Antarctic sea (PolarSeas_WhichPole), using the        - |
#         external script comp_seaiceindex.py                                                             - |
#         (sea_ice_diag_tools repository) applied to a mask file describing the individual seas and       - |
#         a grid file giving the cell areas. If not provided by the user, the mask file for the           - |
#         individual seas is computed by create_mask_regions.py from the sea_ice_diag_tools repository    - |
# --                                                                                                      - /
# --                                                                                                     - /
# --      Contact : virginie.guemas@meteo.fr                                                            - /
# --      History : Created September 2026   -    virginie.guemas@meteo.fr                             - /
# --                                                                                                  - /
# ---------------------------------------------------------------------------------------------------- /

from os import getcwd
import os
import re
import copy
import subprocess
import numpy as np
import xarray as xr
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# -- Init html index - Example from MyOwnDiag - fonction from CLIMAF library
# -----------------------------------------------------------------------------------
index = header(atlas_head_title, style_file=style_file)
# -- start_line (CliMAF) puts the title of each table line in a list item (<li>), shown with a
# -- bullet: the bullets are hidden on this page only
index += '<style>li {list-style-type: none;}</style>\n'


def sanitize(name):
    """Turn a sea/model name into a safe token for file names."""
    # Replace every character other than letter or number by _ (/-:) and join
    # together in a safe name all the initial and replaced characters
    cleaned = "".join(c if c.isalnum() else "_" for c in name)
    return re.sub(r"_+", "_", cleaned).strip("_")


def model_label_of(wmodel):
    """Identifier for a simulation or an observation, used to look it up in the PolarSeas_*
    per-simulation dictionaries (params_PolarSeas.py) and in log/error messages: its
    customname if defined, else its experiment if defined (simulations), else its project if
    defined (observations, which usually have no experiment), else unknown dataset."""
    return wmodel.get('customname', wmodel.get('experiment', wmodel.get('project', 'unknown dataset')))


# -- Generic name for the variables on which the area-weighted sum should be
# -- computed : 'sic' -> sea ice extent, 'sit' -> sea ice volume.
# -- Fixed names (not a user parameter). A correspondance is set in
# -- params_PolarSeas.py to find the actual netcdf variables for a given
# -- simulation through PolarSeas_variable_names.
SEA_ICE_VARIABLES = ['sic', 'sit']

# -- File names for the cache files (stored in one directory per experiment)
# -- sie/siv = sea ice extent/volume (area-weighted sum)
# -- The cached series are always monthly (seasonal means are computed when plotting,
# -- see seasonal_mean_complete_years)
CACHE_VARIABLE_LABELS = {
    'sic': 'sie',
    'sit': 'siv',
}

# -- Attribute of each sea, in the output files of comp_seaiceindex.py, holding the total area
# -- of the sea on the grid of the simulation/observation (in m2)
SEA_AREA_ATTRIBUTE = 'total_area_m2'  # at the time of writing

# -- (color, linestyle) for the observations (PolarSeas_obs), so that
# -- they stand out from the simulations (colors of SIM_COLORS, solid lines)
OBS_STYLES = [('black', '-'), ('black', '--'), ('black', ':'), ('black', '-.'),
              ('grey', '-'), ('grey', '--'), ('grey', ':'), ('grey', '-.')]

# -- Colors of the simulations (solid lines): the default matplotlib colors without its grey
# -- (kept for the observations). A simulation gets the color of its rank among all the
# -- simulations of datasets_setup.py, so that it keeps the same color on every plot, even
# -- when other simulations are missing from some of them (colors repeat beyond 9 simulations)
SIM_COLORS = ['tab:blue', 'tab:orange', 'tab:green', 'tab:red', 'tab:purple',
              'tab:brown', 'tab:pink', 'tab:olive', 'tab:cyan']

# -- Accepted values of PolarSeas_WhichPole (params_PolarSeas.py), compared after str() and
# -- lower(), so that 'North', 'NORTH', 'N', 'South', 'SOUTH', 'S', 'BOTH', 'Both' and
# -- 2 (integer or string) are all understood, and associated to the pole(s) they stand for
WHICHPOLE_VALUES = {
    'north': ['north'],
    'n': ['north'],
    'south': ['south'],
    's': ['south'],
    'both': ['north', 'south'],
    '2': ['north', 'south'],
}

# -- Settings of each pole: name used in the titles, prefix of its optional parameters in
# -- params_PolarSeas.py (Arctic_latcutoff, Arctic_seas_list, Antarctic_latcutoff,
# -- Antarctic_seas_list), polar map written by check_masks.py and option of check_masks.py
# -- giving the seas to draw on that map
POLE_SETTINGS = {
    'north': dict(name='Arctic', check_masks_png='check_masks_arctic.png',
                  check_masks_option='--arctic_seas'),
    'south': dict(name='Antarctic', check_masks_png='check_masks_antarctic.png',
                  check_masks_option='--antarctic_seas'),
}

# -- Seas plotted for each pole when <Arctic/Antarctic>_seas_list is not provided in
# -- params_PolarSeas.py: the individual seas of the mask files written by create_mask_regions.py,
# -- the same as on the maps of check_masks.py (globocea, nhemisph, shemisph, mediterr, framstra,
# -- framstru, framstrv, tryoshni are left out). A mask file which contains
# -- none of the seas of a pole (e.g. a mask file built by the user with other sea names)
# -- requires <Arctic/Antarctic>_seas_list for that pole
STANDARD_SEAS = {
    'north': ['arcticoc', 'centrarc', 'wcentarc', 'ecentarc', 'eastsibe',
              'laptevse', 'karaseax', 'barentse', 'whitesea', 'greenlds',
              'norwegia', 'icelands', 'davisstr', 'hudsonst', 'hudsonba',
              'baffinba', 'lincolns', 'nwpassag', 'beaufort', 'chukchis',
              'margseas'],
    'south': ['antarcti', 'rossseax', 'amundsen', 'bellings', 'weddells',
              'lazarevs', 'riiserla', 'cosmonau', 'cooperat', 'davissea',
              'mawsonse', 'dumontdu', 'somovsea'],
}

# -- Default southernmost (northernmost for the Antarctic) absolute latitude shown on the polar
# -- maps of the seas, as in check_masks.py
DEFAULT_LATCUTOFF = 45.


def latest_year_of_wmodel(wmodel):
    """Latest year covered by an experiment or observation described in wmodel dictionary after its
    period has been detected by get_period_manager. This function relies on build_period_str()."""
    # build_period_str return a chain of characters holding the first and last dates
    # then re.findall(r'\d{4}' finds the groups of 4 consecutive digits, months are dropped
    # at this stage because there are only 2 digits.
    # WARNING : this function would not work if CLIMAF starts handling daily data
    years = re.findall(r'\d{4}', str(build_period_str(wmodel)))
    return int(years[-1]) if years else None


def latest_year_in_ncfile(ncfile):
    """Latest year of a netcdf file whose variables have time as first dimension (e.g. the
    per-sea cache files written by comp_seaiceindex.py): last value of the first dimension
    of its first variable."""
    if not os.path.exists(ncfile):
        return None
    # If there is no netcdf file yet, this function returns None
    try:
        cached = xr.open_dataset(ncfile)
        first_var = next(iter(cached.data_vars), None)
        # iter iterates on the keys of cached.data_vars dictionary and next takes the
        # first, if there is none, first_var becomes None (very unlikely but in case ...)
        if first_var is None:
            cached.close()
            return None
        # If the netcdf file is empty, this function returns None
        time_dim = cached[first_var].dims[0]
        times = cached[time_dim].values
        cached.close()
        return int(str(times[-1])[:4]) if len(times) else None
        # times[-1] is the last date of the file, its first four digits are the year
    except Exception:
        return None
    # If for any reason the last year of the file can not be computed, this function returns None


def seas_in_ncfile(ncfile):
    """Set of seas contained in a per-sea cache file written by comp_seaiceindex.py (one variable
    per sea of its mask file); empty set if it cannot be read (for example if it does not exist)."""
    try:
        with xr.open_dataset(ncfile) as cached:
            return set(cached.data_vars)
    except Exception:
        return set()


# -- Message issued by comp_seaiceindex.py when the field has missing values within a sea
SEA_WARNING_PATTERN = re.compile(r"Missing values found in field for sea '([^']+)' where mask == 1"
                                 r"(?: \([^)]*\))?")
# group(0) is the entire message
# [^']+ means one or more character that are not '
# ([^']+) captures the name of the sea as group(1)
# (?: \([^)]*\))? : optional text between parentheses after the message, e.g. the percentage of
# missing values '(2.3% of the sea points, over all the 174 time steps with data)', kept in the message
# (?: ... )? recognizes this optional text without capturing it as group(2)
# \([^)]*\) means any characters between parentheses except a closing parenthesis
# WARNING : if the comp_seaiceindex message were to change, the change should be reflected in
# SEA_WARNING_PATTERN otherwise the PolarSeas option could not detect it


def report_failed_comput(message_failed_comput, message):
    """Prints a message (why a diagnostic (sea ice extent/volume) could not be computed from
    a simulation or observation) in the log and stores it in the list of messages named
    message_failed_comput, to be shown on the atlas page. A message already
    in the list (e.g. same missing grid file for sic and sit) is not added twice.
    This function is used to store the error messages which prevent the computation in
    message_failed_comput, but also the warning messages about wrong user settings in
    message_warnings: those which do not prevent the computation (a default value is used
    instead, or some results may be missing or incorrectly labelled)."""
    print("PolarSeas: " + message)
    if message not in message_failed_comput:
        message_failed_comput.append(message)


def warnings_file_of(cache_file):
    """Defines a filename for the text file, next to a per-sea cache file, holding the
    'missing values' warnings issued by comp_seaiceindex.py when it computed that cache
    file (one per line, may be empty).
    This file allows to store information that will be printed on the Atlas html page later."""
    return cache_file + '.warnings'


def write_sea_warnings(cache_file, stderr):
    """From the standard error of comp_seaiceindex.py, all the 'missing values' warnings
    related to a cache_file are stored into a text file named cache_file.warnings."""
    with open(warnings_file_of(cache_file), 'w') as f:
    # A cache_file_name.warnings text file is opened, overwritten if there was one before
        for match in SEA_WARNING_PATTERN.finditer(stderr):
        # We find all occurrences (finditer) of the warning message about missing values
        # (SEA_WARNING_PATTERN) in a sea in the standard error output of comp_seaiceindex.py
            f.write(match.group(0) + '\n')
            # match.group(0) is the full error message output by comp_seaiceindex.py without
            # the path of the script nor the warnings.warn added by python


def read_sea_warnings(cache_file):
    """Builds a dictionary holding for each sea name as a key : the 'missing values' warning
    message, as kept by write_sea_warnings."""
    sea_warnings = dict()
    if os.path.exists(warnings_file_of(cache_file)):
    # If the cache_file_name.warnings file exists, we read it
        with open(warnings_file_of(cache_file)) as f:
            for line in f:
                # Each line in this file should correspond with a sea with missing values
                match = SEA_WARNING_PATTERN.search(line)
                # SEA_WARNING_PATTERN is the generic error message from comp_seaiceindex
                # match is a Match object holding the full error message with the actual sea
                # name in match.group(0) and the sea name in match.group(1) because a set of
                # parenthesis was included in SEA_WARNING_PATTERN to be able to isolate that
                # sea name
                if match:
                    sea_warnings[match.group(1)] = match.group(0)
                    # If we find an occurrence, we add an element to the dictionary
    return sea_warnings


def unhandled_frequency(wmodel):
    """'daily' or 'yearly' if the dataset described by the dictionary wmodel (datasets_setup.py or
    PolarSeas_obs) holds data at a frequency which this atlas does not handle yet, None otherwise
    (monthly data):
      - 'daily' for 'daily' (or 'day') as 'frequency', or a CMIP table name containing 'day'
        (e.g. 'SIday')
      - 'yearly' for 'yearly' (or 'year', 'annual', 'yr') as 'frequency', or a CMIP table name
        containing 'yr' (e.g. 'Oyr')
    Only 'frequency' is checked, since it is the frequency with which PolarSeas reads the data
    (through get_period_manager): 'ts_frequency', which other C-ESM-EP options use for their
    time series (frequency_manager_for_diag), is not used by PolarSeas"""
    frequency = str(wmodel.get('frequency', '')).lower()
    # If 'frequency' is not a key of wmodel, the default is ''
    table = str(wmodel.get('table', '')).lower()
    # If 'table' is not a key of wmodel, the default is ''. 'table' exists only for the CMIP5/CMIP6
    # projects of CliMAF (e.g. table='SImon' or 'SIday'), where the frequency is often given by the
    # table rather than by 'frequency'; it is absent for the CNRM projects and the observations, so
    # that the tests on table below have no effect for them
    if frequency in ('daily', 'day') or 'day' in table:
        return 'daily'
    if frequency in ('yearly', 'year', 'annual', 'yr') or 'yr' in table:
        return 'yearly'
        # yearly data would give empty curves without this check: the seasonal means keep only
        # the years with all the months of the season, and yearly data have one value per year
        # Handling yearly data will be added in the future
    return None


def covers_sea(obs_seas, label, sea):
    """False if the observation product designated by label is restricted, by the key 'seas'
    of its PolarSeas_obs entry (sent here through the dictionary obs_seas), to a list of seas
    which does not include the sea named sea (e.g. this product does not cover that sea);
    True otherwise (simulations, and observations without such a restriction).
    If obs_seas gives None for a label, or has no entry for it (simulations), this function returns
    True and all the seas are plotted. """
    seas_of_label = obs_seas.get(label)
    return seas_of_label is None or sea in seas_of_label


def sea_areas_text(sea, label_groups, seaindex_files):
    """ From an input sea (ex: centrarc), and for groups of experiment and observation
    labels (typically customname) sharing the same grid and sea mask file, this function returns
    a line to be printed later on the html atlas page, listing the area of that sea once per
    group (e.g. 'REF1, REF3: 1424; nsidc_cdr_v6: 1376'): the area is not necessarily the same
    from one grid to another, but it is the same for all the datasets of a group. It needs a
    dictionary containing for each variable and each label, its cache file : seaindex_files.
    The sea area is read in the SEA_AREA_ATTRIBUTE attribute of the cache file (in m2) and
    returned in thousand km2. """
    parts = []
    # We define a list which will hold the parts of the final line to print
    for labels in label_groups:
        # We loop on the groups of experiments and observations sharing a grid
        area = None
        for label in labels:
            # The area is read in the cache of the first dataset of the group which has one
            for variable in SEA_ICE_VARIABLES:
                # We loop on the sea ice variables ('sic', 'sit') just in case some are missing
                # because it is the same land/sea mask for all variables of a given experiment
                # but observations often have only one of the variables
                outfile = seaindex_files.get(variable, dict()).get(label)
                # seaindex_files = { variable : { model_label, cache_file } , variable : ... }
                # We get the cache file corresponding to that label and that variable, None if there
                # isn't any cache. We need to use get to avoid a crash when a variable isn't there.
                if outfile is None or not os.path.exists(outfile):
                    continue # If we don't have any cache file, we go to next variable
                with xr.open_dataset(outfile) as out_ds:
                    if sea in out_ds.data_vars and SEA_AREA_ATTRIBUTE in out_ds[sea].attrs:
                    # We look for the SEA_AREA_ATTRIBUTE attribute in the cache file we found
                    # It should contain the area of the sea on that grid
                        area = float(out_ds[sea].attrs[SEA_AREA_ATTRIBUTE]) / 1e9
                    # / 1e9 converts m2 into thousand km2
                if area is not None:
                    break
                # If we found the area of the sea for one variable, we skip the next variable
            if area is not None:
                break
            # If we found the area of the sea for one dataset, we skip the next datasets of the group
        parts.append('%s: %s' % (', '.join(labels), 'unknown' if area is None else '%.0f' % area))
        # We add to parts the labels of the group followed by the area if found, unknown if not
    return '; '.join(parts)


def chunked_in_time(da, chunk_time):
    """da read by pieces of chunk_time time steps along its first dimension (time) with dask,
    so that operations on it never load the whole field in RAM; da unchanged if
    chunk_time is None/0, if da has no time dimension (2 dimensions or less, e.g. a single
    (y, x) field) or if dask is not available."""
    if not chunk_time or da.ndim <= 2:
    # da.ndim provides the number of dimensions: with 2 dimensions or less, da is at most a
    # single (y, x) field without any time dimension to split along (and with 0 dimension,
    # da.dims[0] after try would crash)
        return da
    try:
        return da.chunk({da.dims[0]: chunk_time})
    except (ImportError, ValueError) as e:
        print("PolarSeas: data could not be chunked (is dask installed ?), read at once -> %s" % e)
        return da


def percent_scale(datafile, netcdf_variable, chunk_time):
    """Scale factor turning the sea ice concentration netcdf_variable of datafile into a
    fraction (0-1). This scale factor will be needed for comp_seaiceindex.py through --scale:
    0.01 if the concentration is published as a percentage (0-100, detected by a maximum above
    1.5), 1 otherwise. The field is read by pieces of chunk_time time steps (see chunked_in_time)."""
    with xr.open_dataset(datafile) as dataset:
        field = chunked_in_time(dataset[netcdf_variable], chunk_time)
        return 0.01 if float(field.max()) > 1.5 else 1.


# -- Initials of the 12 calendar months, January first
MONTH_INITIALS = 'JFMAMJJASOND'


def season_months(season):
    """Returns a list of numbers from 1 to 12 indicating the position in the year of each month
    in the argument season, in the order they appear in the argument season, except for
    'ANM' which returns [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] (ANM = annual means for
    consistency with the other diagnostics of CESMEP). season can be across the
    end of the year: 'DJF' -> [12, 1, 2], 'JJA' -> [6, 7, 8], 'NDJFMA' -> [11, 12, 1, 2, 3, 4],
    'JASONDJFMAMJ' -> July to June. The initials must match one single run of consecutive
    months: 'J', 'M', 'A' alone are ambiguous. Raises ValueError otherwise."""
    season = season.upper() # Turn to upper cases if not already
    if season == 'ANM': # Treated first because it is the only valid season which is not
        # passed through initials of months
        return list(range(1, 13))
    if not 1 <= len(season) <= 12:
        raise ValueError("season '%s' should be 'ANM' or 1 to 12 month initials" % season)
        # The raise ValueError allows to send an error message to the main script which will
        # capture it and print in the log that the season requested by the user was not
        # understood and annual means will be used instead
    # starts holds all possible starting months of 'season' from O for January to 11 for
    # December (0 to 11 to be python positions in MONTH_INITIALS - different from the
    # months that will be output and range between 1 and 12)
    # Initially, every month is a possible start; then, letter by letter of 'season', we
    # only keep those whose i-th following month has the i-th letter
    # of season as initial ((start + i) % 12 goes on from December to January).
    # At the end, starts should hold a single value, but it can hold several ('J', 'M' or 'A'
    # alone: ambiguous) or none (initials not following each other in the calendar)
    #
    starts = list(range(12))
         # initially every month from J to D could be the beginning of 'season'
    for i in range(len(season)):          # i-th letter of season
        kept = []
        for start in starts:              # possible starting months still left
            if MONTH_INITIALS[(start + i) % 12] == season[i]:
            # We find all occurrences of letter 0 of 'season' in MONTH_INITIALS
            # We only keep those positions in starts
            # Then we find all occurrences of letter 1 of 'season' right after
            # an occurrence of letter 0 of 'season' within MONTH_INTIALS and so on
            # Crossing the end of the year is allowed thanks to % 12
                kept.append(start)
        starts = kept
    if len(starts) != 1:
        # We should end up with only one possibility as a first month for 'season'
        # within MONTH_INITIALS
        raise ValueError("season '%s' is %s" % (season, 'ambiguous' if starts else
                                                 'not a list of consecutive month initials'))
        # Otherwise, we will send an error message to the main script to be printed
        # in the log together with the information that this season is skipped. If it
        # was the only season requested, annual means will be used instead.
    return [(starts[0] + i) % 12 + 1 for i in range(len(season))]
    # Once we know for sure which is the number (from 1 to 12) of the first month
    # of 'season', we can list the numbers of all months of the season
    # +1 is because we list the months as 1 to 12 whereas position in python are indexed
    # from 0 (in MONTH_INITIALS)


def without_duplicate_dates(da):
    """Removes the repeated dates of a time series da (time as first dimension). They appear
    when the input files of a simulation overlap (e.g. two sets of files covering the same
    years, concatenated by CliMAF): each year would then hold 24 months instead of 12, and
    seasonal_mean_complete_years would drop it as incomplete. Only the first value of each
    date is kept, and the dates are sorted.
    Returns a tuple: (da without repeated dates, number of values removed, True if the
    removed values were identical to the kept ones)."""
    time_dim = da.dims[0]
    # da has only one dimension : a time dimension
    first = da.drop_duplicates(time_dim, keep='first')
    # first keeps only one value per date, the first found in da
    n_removed = da.sizes[time_dim] - first.sizes[time_dim]
    # we count the number of values removed
    if n_removed == 0:
        return da, 0, True
        # Nothing to remove: da is returned as it is
    last = da.drop_duplicates(time_dim, keep='last')
    # last keeps only one value per date, the last found in da
    identical = bool(((first == last) | (first.isnull() & last.isnull())).all())
    # first == last matches the values date by date and returns an array of True/False if values
    # are the same/different for each date, if first and last both have NaN for a given
    # date, this first test would return False, hence we need a second test to check whether
    # both are NaN with isnull
    # we obtain an array of True / False if values are the same (including both NaN) / different
    # then .all() returns True if all values of this array are True
    # we change the True / False result from an array to a simple boolean with the bool function
    # identical = True means each single value of last and first is the same
    return first.sortby(time_dim), n_removed, identical


def seasonal_mean_complete_years(da, months):
    """From a monthly time series data array da (time as first dimension), and a
    list of calendar months (between 1 and 12) within the season, this function computes
    seasonal averages and returns a time series in which the time dimension holds one
    value per year, along a 'year' dimension (integer years). A season with missing months
    (start/end of a series, data gap) is dropped rather than giving a mean skewed towards
    the months present. A season across the end of the year (e.g. DJF) is assigned to the
    year of its last month (DJF 1980 = December 1979 to February 1980)."""
    time_dim = da.dims[0] # time should be the first dimension
    da = da.where(da[time_dim].dt.month.isin(months), drop=True)
    if da.sizes[time_dim] == 0:
        return xr.DataArray(np.array([]), dims='year', coords=dict(year=np.array([], dtype=int)))
        # If there is no occurrence of the months requested by the user in the input da,
        # we return an empty xarray of seasonal means
    # Months coming before January in the season (e.g. December in DJF) should be associated and
    # averaged within the season of the next year
    next_year_months = months[:months.index(1)] if 1 in months else []
    # 'if 1 in months' checks whether January is part of the season, in that case, the season might
    # cross the end of the year and we need to reattribute some months before January to next year
    # [:months.index(1)] takes all the values before the one having value 1 (January)
    date_year = da[time_dim].dt.year
    in_next_year = da[time_dim].dt.month.isin(next_year_months)
    # True/False : if a month is before January in the season, its year will be shifted to next
    # so as to be averaged in the correct season
    season_year = xr.where(in_next_year, date_year + 1, date_year).rename('year')
    # Year of the season of each da value: year + 1 for the months coming before January
    valid_months = da.notnull().groupby(season_year).sum()
    # season_year is the key to gather data to be averaged together : same season_year, same average
    # valid_months is the number of months in a season which are not NaN/Inf/None - a time series
    # as long as the seasonal time series computed below and which discard the NaN/Ind/None in its average
    seasonal = da.groupby(season_year).mean()
    return seasonal.where(valid_months == len(months), drop=True)
    # We drop all seasonal means which were computed from less months than the total number of months
    # in the input argument months


def plotted_series(da, months, period='full'):
    """Returns a tuple (x values, y values) to be plotted from a monthly time series
    da which already holds at this stage the data in the units to be plotted (e.g. /1e12)
    months can be None or a list of numbers between 1 and 12 computed by
    season_months from a season of PolarSeas_seasons provided in params_PolarSeas.py,
    If months is None, the function returns the original da monthly values together with
    its original monthly time axis.
    If months is a list of months, this functions computes seasonal averages through
    the seasonal_mean_complete_years function using the list of months provided as argument
    months and returns the list of years those seasons are associated with.
    If period = 'full', we keep all the entire time series (default). If period = 'YYYY-YYYY',
    we only keep the dates falling inside this year interval (empty arrays if there is none)."""
    seasonal = bool(months) # True if months is a list of numbers / False if it is None
    if seasonal:
        da = seasonal_mean_complete_years(da, months)
        # da now holds one value per complete season, along a 'year' dimension of integer years
    time_dim = da.dims[0]
    # da has only one dimension : a time dimension
    if period != 'full':
        first, last = [int(year) for year in period.split('-')]
        # We get the first and last year of the period to be plotted
        years = da[time_dim] if seasonal else da[time_dim].dt.year
        # Year of each value (repeated 12 times per year for monthly data)
        da = da.where((years >= first) & (years <= last), drop=True)
        # We select the data within this period
    return da[time_dim].values, da.values
    # In case of annual/seasonal means, the x values look like [YYYY, YYYY .... YYYY]
    # In case of monthly time series, they look like [YYYY-MM-DD, YYYY-MM-DD,  .... ]
    # It is a numpy array of datetime64 or cftime for monthly time series, integers for seasonal.


def obs_climatology_curve(da, clim_period, months, sim_times):
    """Computes a climatology of an observed time series da (time as first dimension) over
    clim_period ('full' or 'YYYY-YYYY') and repeats it along the time dimension sim_times
    of the experiments. For annual or seasonal means, a single mean value is repeated each
    year. For monthly climatologies, the mean of each calendar month is repeated in cycles.
    The input argument months is the list of calendar months of the season (obtained by
    season_months), or None for monthly values (for 'monthly' in PolarSeas_seasons).
    The output is a tuple :
    (values along sim_times, first year, last year of the climatology), or None if no
    observation falls within clim_period.
    da is a monthly series: if months is given, its seasonal means are first computed from
    complete seasons only (using seasonal_mean_complete_years)."""
    seasonal = bool(months) # True if months is a list of numbers / False if it is None
    if seasonal:
        da = seasonal_mean_complete_years(da, months)
        # da now holds one value per complete season, along a 'year' dimension of integer years
    time_dim = da.dims[0]
    # time_dim is the name of the time dimension from the input da file (sea ice extent/volume)
    years = da[time_dim] if seasonal else da[time_dim].dt.year
    # years holds only the years of each time step (repeated 12 times per year for monthly data)
    if clim_period != 'full':
        first, last = [int(year) for year in clim_period.split('-')]
        # We get the first and last year of the period on which to compute the climatology
        da = da.where((years >= first) & (years <= last), drop=True)
        # We select the data within this period
        years = years[(years >= first) & (years <= last)]
        # years is updated to become the years of each time step within the selected period
    if da.sizes[time_dim] == 0:
        return None
    # The output of this function is None if no data was found inside the clim_period
    # (or, for seasonal means, if no complete season was found)
    if seasonal:
        # If we have seasonal or annual means, we repeat those for as long as the experiment
        values = np.full(len(sim_times), float(da.mean()))
    else:
        monthly_clim = da.groupby(time_dim + '.month').mean().reindex(month=range(1, 13))
        # time_dim.month is the key to gather data by month for groupby to average.
        # If some months are never observed (ex: summer months for CryoSat),
        # reindex adds those missing months with a NaN
        sim_months = xr.DataArray(sim_times, dims='doesnotmatter').dt.month
        # sim_times is a numpy array of datetime64 values that needs to be converted
        # to an Xarray so that we can use .dt.month to pick the month of each point
        # on the time axis to build sim_months
        values = monthly_clim.sel(month=sim_months).values
        # Knowing the month of each point on the time axis (in sim_months), we can
        # select the correct monthly value from the monthly climatology monthly_clim
        # so that values is a monthly climatology repeated in cycle
    return values, int(years.min()), int(years.max())


if do_PolarSeas_timeseries:
    #
    # ==> -- Control the size of the thumbnail -> thumbN_size
    # Note: thumbnail_size is None in share/default/default_atlas_settings.py, and can be set
    # in params_PolarSeas.py (only read for this component); thumbnail_size_global otherwise
    # -----------------------------------------------------------------------------------------
    if thumbnail_size:
        thumbN_size = thumbnail_size
    else:
        thumbN_size = thumbnail_size_global
    #
    # ==> -- Season(s) from PolarSeas_seasons in params_PolarSeas.py: a single season or a list of
    # ==> -- seasons. Each season can be 'ANM', a series of month initials such as 'DJF' or 'NDJFMA',
    # ==> -- or 'monthly' for monthly values. If PolarSeas_seasons is not provided or provided with
    # ==> -- only invalid seasons, 'ANM' (annual means) is used. An invalid season is skipped.
    # -----------------------------------------------------------------------------------------
    requested_seasons = PolarSeas_seasons if 'PolarSeas_seasons' in dir() else 'ANM'
    if isinstance(requested_seasons, str):
        requested_seasons = [requested_seasons]
        # requested_seasons becomes a list of strings, one for each season
    # message_failed_comput is a list created to gather error messages as strings of characters
    # which were intended for the logs. Those are captured to be printed on the atlas before
    # the figures in addition to the logs : invalid season, missing grid, mask, data...
    message_failed_comput = []
    # message_warnings gathers, the same way (through report_failed_comput), the messages about
    # settings of params_PolarSeas.py or datasets_setup.py which are probably wrong but do not
    # prevent the computation (a default value is used instead, or the results may be affected);
    # they are shown in red on the atlas page with 'Warning - ' instead of 'Not computed - '
    message_warnings = []
    season_specs = []
    # season_specs is a list of (season_label, season_month_list) tuples, one (label, month) tuple
    # for each valid season, in the order given by PolarSeas_seasons (season_month_list is None
    # for 'monthly'); the figures are produced, and gathered in the atlas page, season by season
    for season in requested_seasons:
        season = str(season) # Only in case of typing error - error message printed with this
        try:
            season_month_list = None if season.lower() == 'monthly' else season_months(season)
            # season_months is a function defined above to turn a season defined as a string
            # of characters into a list of integers corresponding to the months in that season
            # if the season is not valid, an error message is printed and that season is skipped.
        except ValueError as e:
            report_failed_comput(message_failed_comput, "%s, season ignored" % e)
            # with an invalid season, the error message is printed in the log and on the atlas page.
            continue
            # we skip that season and go to next
        season_label = 'monthly' if season_month_list is None else season.upper()
        # only valid seasons get a label
        if season_label not in [label for (label, months) in season_specs]:
            # a season given twice is only plotted once
            season_specs.append((season_label, season_month_list))
            # we include, for this valid season, a tuple holding its label and the list of integers
            # pointing at the months it includes
    if not season_specs:
        report_failed_comput(message_failed_comput,
                             "no valid season in PolarSeas_seasons, using 'ANM' (annual means) instead")
        season_specs = [('ANM', season_months('ANM'))]
        # we use annual means if no valid season was specified by the user
    #
    # ==> -- Pole(s) to plot (PolarSeas_WhichPole in params_PolarSeas.py): 'north' (Arctic seas),
    # ==> -- 'south' (Antarctic seas) or 'both' (Arctic then Antarctic on the same page);
    # ==> -- 'both' if argument not provided by the user or invalid
    # -----------------------------------------------------------------------------------------
    which_pole = PolarSeas_WhichPole if 'PolarSeas_WhichPole' in dir() else 'both'
    poles = WHICHPOLE_VALUES.get(str(which_pole).strip().lower())
    # str() turns a potential integer 2 into a string of characters, strip() removes spaces typed
    # around the user input, lower() turns everything into lowercase so that NORTH and north are
    # equivalent ...
    # poles becomes None if the user input value is not a key of WHICHPOLE_VALUES (see above)
    if poles is None:
        report_failed_comput(message_warnings, "PolarSeas_WhichPole = %r should be 'north', "
                             "'south' or 'both', using 'both'" % (which_pole,))
        # %r (repr) shows strings with their quotes, so that the string '2' and the number 2, or spaces
        # typed around a word, can be told apart in the warning
        # which_pole is inserted in a tuple of one element (which_pole,) so that it is printed
        # whatever the user wrote, even a tuple, which % would otherwise unpack as several arguments
        poles = WHICHPOLE_VALUES['both']
    #
    # ==> -- Settings specific to each pole (optional, in params_PolarSeas.py):
    # ==> --   <Arctic/Antarctic>_latcutoff : absolute latitude at which the polar maps of the seas
    # ==> --                                  are cut off (DEFAULT_LATCUTOFF if not provided)
    # ==> --   <Arctic/Antarctic>_seas_list : seas to plot (if not provided: the seas of STANDARD_SEAS
    # ==> --                                  for this pole found in the mask files, see below)
    # ==> -- pole_specs : pole -> dict(name, latcutoff, seas_list), for the pole(s) to plot
    # -----------------------------------------------------------------------------------------
    pole_specs = dict()
    for pole in poles:
        # poles is ['north'], ['south'] or ['north','south'] according to WHICHPOLE_VALUES
        pole_name = POLE_SETTINGS[pole]['name']
        # pole_name is 'Arctic' or 'Antarctic', the prefix of the parameters for this pole
        user_latcutoff = globals().get(pole_name + '_latcutoff')
        # globals() is the dictionary of all the variables defined so far, including those of
        # params_PolarSeas.py; get returns None if <pole_name>_latcutoff is not defined there
        # using dir() is not suitable here because the name of the variable is built within the loop
        if user_latcutoff is None:
            latcutoff = DEFAULT_LATCUTOFF
        else:
            try:
                latcutoff = abs(float(user_latcutoff))
                # float() also accepts a number written as a string (e.g. '50'); check_masks.py
                # expects an absolute latitude (e.g. 50 for 50S): -50 is accepted in params_PolarSeas.py
                # and turned into 50 by abs() for check_masks.py
            except (TypeError, ValueError):
                latcutoff = None
                # not a number (e.g. 'abc' or a list): float() fails, which would stop the atlas
            if latcutoff is None or not 0. < latcutoff < 90.:
                # e.g. 100 or 90: no grid cell would be kept by check_masks.py, which would give
                # an empty map
                report_failed_comput(message_warnings, "%s_latcutoff = %r should be a latitude between "
                                     "0 and 90, using %g" % (pole_name, user_latcutoff, DEFAULT_LATCUTOFF))
                latcutoff = DEFAULT_LATCUTOFF
        seas_list = globals().get(pole_name + '_seas_list')
        # globals() is the dictionary of all the variables defined so far, including those of
        # params_PolarSeas.py; get returns None if <pole_name>_seas_list is not defined there
        # using dir() is not suitable here because the name of the variable is built within the loop
        if isinstance(seas_list, str):
            seas_list = [seas_list]
            # a single sea given as a string becomes a list
        if seas_list is not None and not isinstance(seas_list, (list, tuple)):
            report_failed_comput(message_warnings, "%s_seas_list = %r should be a list of sea names, using "
                                 "the standard %s seas of create_mask_regions.py"
                                 % (pole_name, seas_list, pole_name))
            seas_list = None
        if not seas_list:
            # not provided, None or empty list: None. In that case, the seas of STANDARD_SEAS for
            # this pole found in the mask files are plotted (seas_per_pole below)
            seas_list = None
        pole_specs[pole] = dict(name=pole_name, latcutoff=latcutoff,
                                seas_list=None if seas_list is None else list(seas_list))
    #
    # ==> -- Open the section and an html file - Function from CLIMAF library
    # -----------------------------------------------------------------------------------------
    if len(poles) > 1:
        seas_title = 'polar'
        # both poles: 'Sea ice extent and volume per polar sea'
    else:
        seas_title = pole_specs[poles[0]]['name']
        # one pole: 'Arctic' or 'Antarctic'
    index += section("Sea ice extent and volume per %s sea" % seas_title, level=4)
    #
    # ==> -- Number of time steps read at once when processing the data (None: all at once)
    # -----------------------------------------------------------------------------------------
    chunk_time = PolarSeas_chunk_time if 'PolarSeas_chunk_time' in dir() else None
    #
    # ==> -- Concentration threshold (fraction) above which a grid cell counts in the sea ice extent
    # -----------------------------------------------------------------------------------------
    extent_threshold = PolarSeas_extent_threshold if 'PolarSeas_extent_threshold' in dir() else 0.15
    if not isinstance(extent_threshold, (int, float)) or not 0. < extent_threshold <= 1.:
        # e.g. 15 instead of 0.15: no grid cell would reach it, and the extent would be 0
        report_failed_comput(message_warnings, "PolarSeas_extent_threshold = %s should be a fraction "
                             "between 0 and 1 (e.g. 0.15 for 15%%), using 0.15" % extent_threshold)
        extent_threshold = 0.15
    #
    # ==> -- What to plot when some simulations are missing for a sea/variable
    # -----------------------------------------------------------------------------------------
    on_missing_simulations = PolarSeas_on_missing_simulations \
        if 'PolarSeas_on_missing_simulations' in dir() else 'error'
    if on_missing_simulations not in ('error', 'partial'):
        report_failed_comput(message_warnings, "PolarSeas_on_missing_simulations = '%s' should be "
                             "'error' or 'partial', using 'error'" % on_missing_simulations)
        on_missing_simulations = 'error'
    #
    # Working directory (PolarSeas_workdir in params_PolarSeas.py, or PolarSeas_workfiles
    # under the execution directory by default), created if non-existant already
    # -----------------------------------------------------------------------------------------
    if 'PolarSeas_workdir' in dir() and PolarSeas_workdir:
        workdir = PolarSeas_workdir
    else:
        workdir = os.path.join(getcwd(), 'PolarSeas_workfiles')
    if not os.path.isdir(workdir):
        os.makedirs(workdir)
    #
    # Complete path to the scripts required for the diagnostics under PolarSeas
    # -----------------------------------------------------------------------------------------
    comp_seaiceindex_script = os.path.join(PolarSeas_tools_dir, 'comp_seaiceindex.py')
    create_mask_regions_script = os.path.join(PolarSeas_tools_dir, 'masks', 'create_mask_regions.py')
    check_masks_script = os.path.join(PolarSeas_tools_dir, 'masks', 'check_masks.py')
    if not os.path.exists(check_masks_script):
        # -- Not blocking: only the maps of the seas are missing from the page
        report_failed_comput(message_warnings, "check_masks.py not found at %s ; check PolarSeas_tools_dir "
                                               "in params_PolarSeas.py, the maps of the seas are not plotted"
                                               % check_masks_script)
        print("PolarSeas: check_masks.py not found at %s, the maps of the seas are not plotted"
              % check_masks_script)
    #
    # Writing error messages in the html page - functions used from CLIMAF library
    # -----------------------------------------------------------------------------------------
    if not os.path.exists(comp_seaiceindex_script):
        index += open_table()
        index += start_line('Error')
        index += "comp_seaiceindex.py not found at %s ; check PolarSeas_tools_dir in params_PolarSeas.py" \
                  % comp_seaiceindex_script
        index += close_line() + close_table()
        print("PolarSeas: comp_seaiceindex.py not found at %s ; check PolarSeas_tools_dir in "
              "params_PolarSeas.py, atlas not produced" % comp_seaiceindex_script)

    else:
        # -- Simulations may not all share the same grid/land-sea mask (different NEMO
        # -- configurations, resolutions...). PolarSeas_gridfile and PolarSeas_maskfile
        # -- (params_PolarSeas.py) are dictionaries giving, for each simulation (keyed by
        # -- its 'customname', or its 'experiment' if it has none), the grid description file
        # -- to use and the matching polar seas mask file (built on demand if missing). A
        # -- simulation with a grid file but no mask file entry gets one derived automatically
        # -- from its grid file's name, under PolarSeas_cache_dir.
        # -- Simulations sharing the same grid should repeat the same paths: the mask itself is
        # -- then only built once.
        # -----------------------------------------------------------------------------------------
        def resolve_grid_and_mask(wmodel):
            """Returns the complete path for the gridfile if defined in params_PolarSeas.py (None
               if not), the matching maskfile (declared, or derived from the gridfile name if not),
               and the model_label to use for the plots"""
            model_label = model_label_of(wmodel)
            if model_label not in PolarSeas_gridfile:
                return None, None, model_label
            gridfile = PolarSeas_gridfile[model_label]
            if model_label in PolarSeas_maskfile:
                maskfile = PolarSeas_maskfile[model_label]
            else:
                # -- No mask file declared for this simulation in PolarSeas_maskfile: derive
                # -- automatically a name from its grid file's name, under PolarSeas_cache_dir.
                # -- It does not need to exist yet -- ensure_mask() below builds it on demand,
                # -- exactly like any explicitly declared mask file.
                # -- We start from the name of the gridfile without the path and the extension
                grid_name = os.path.splitext(os.path.basename(gridfile))[0]
                # -- Drop 'mesh_mask'/'meshmask' if present: the grid name is typically
                # -- provided before or after it (e.g. 'mesh_mask.cnrmcm7')
                for token in ('mesh_mask', 'meshmask'):
                    grid_name = grid_name.replace(token, '')
                grid_name = grid_name.strip('._-')
                maskfile = os.path.join(PolarSeas_cache_dir, 'masks', 'mask.PolarSeas.%s.nc' % grid_name)
            return gridfile, maskfile, model_label

        def ensure_mask(gridfile, maskfile):
            """Build maskfile from gridfile with create_mask_regions.py if it is missing."""
            if os.path.exists(maskfile):
                return True
            if not os.path.exists(create_mask_regions_script):
                print("PolarSeas: create_mask_regions.py not found at %s ; cannot build %s"
                      % (create_mask_regions_script, maskfile))
                return False
            mask_dir = os.path.dirname(maskfile)
            if not os.path.isdir(mask_dir):
                os.makedirs(mask_dir)
            try:
                # A subprocess rather than an import because the script reads its arguments
                # from the command line, runs at import time and stops with sys.exit() on any
                # error, which would also stop the diagnostics
                subprocess.run(['python3', create_mask_regions_script,
                                 '--maskfile', gridfile, '--gridfile', gridfile,
                                 '--out', maskfile], check=True)
                # check=True allows to capture the error message below
            except Exception as e:
                print("PolarSeas: create_mask_regions.py failed for %s -> %s" % (maskfile, e))
            return os.path.exists(maskfile)

        def list_check_masks_seas(maskfile, pole):
            """List of seas to draw on the map of this pole ('north' or 'south') for this mask file:
            - None if <pole_name>_seas_list is not given in params_PolarSeas.py; check_masks.py then
            uses its own default list
            - the seas of <pole_name>_seas_list found in the mask file otherwise"""
            if pole_specs[pole]['seas_list'] is None:
                return None
            return [sea for sea in pole_specs[pole]['seas_list'] if sea in seas_per_maskfile.get(maskfile, [])]
            # STANDARD_SEAS is not passed to check_masks.py: it contains seas holding other ones
            # (arcticoc, centrarc, margseas, antarcti) which would hide them on the map

        def plot_seas_map(gridfile, maskfile, label, pole):
            """Runs check_masks.py for this grid, label (list of the simulations/observations sharing
            this grid) and pole ('north' or 'south') at each run of the atlas, with the latcutoff and
            the seas of this pole (list_check_masks_seas), and returns its map of the seas renamed
            <mask file name without .nc>_<Arctic/Antarctic>_<label>.png (None if it failed).
            check_masks.py writes check_masks_arctic.png and check_masks_antarctic.png in its current
            directory (workdir here): only the map of this pole is kept.
            MPLBACKEND=Agg avoids the script's closing plt.show() blocking/failing headless."""
            if not os.path.exists(check_masks_script):
                return None
                # already reported on the page
            png = os.path.join(workdir, '%s_%s_%s.png' % (os.path.splitext(os.path.basename(maskfile))[0],
                                                          pole_specs[pole]['name'], sanitize(label)))
            # sanitize(label): spaces, commas, parentheses... of the label replaced by '_'
            # --latcutoff: absolute latitude at which the polar map is cut off
            command = ['python3', check_masks_script, '--gridfile', gridfile, '--mask', maskfile,
                       '--label', label, '--latcutoff', str(pole_specs[pole]['latcutoff'])]
            seas = list_check_masks_seas(maskfile, pole)
            if seas is not None:
                command += [POLE_SETTINGS[pole]['check_masks_option'], ','.join(seas)]
                # --arctic_seas / --antarctic_seas: seas to draw, comma-separated
            try:
                # A subprocess rather than an import because the script reads its arguments
                # from the command line, runs at import time and stops with sys.exit() on any
                # error, which would also stop the diagnostics
                subprocess.run(command, cwd=workdir, check=True, env=dict(os.environ, MPLBACKEND='Agg'))
                # check=True allows to capture the error message below
                os.replace(os.path.join(workdir, POLE_SETTINGS[pole]['check_masks_png']), png)
            except Exception as e:
                print("PolarSeas: check_masks.py failed for %s -> %s" % (label, e))
                return None
            return png

        # -- Datasets to process: the simulations of `models` (datasets_setup.py) followed by the
        # -- observations of PolarSeas_obs (params_PolarSeas.py)
        # -----------------------------------------------------------------------------------------
        # -- We do not change models so we do not really need that copy but for safety
        Wmodels = copy.deepcopy(models)
        # -- Observational references (params_PolarSeas.py) go through exactly the same
        # -- processing as the simulations; their treatment is different only when checking for
        # -- missing observations, when computing their climatologies and when plotting
        Wobs = copy.deepcopy(PolarSeas_obs) if 'PolarSeas_obs' in dir() and PolarSeas_obs else []
        # -- Check of the entries of PolarSeas_obs before any call to CliMAF: a misspelled key
        # -- (e.g. 'projet' instead of 'project') would otherwise only show up later as an obscure
        # -- CliMAF error ("files not usable for ... -> 'project'"). Only the observations are
        # -- checked: the simulations come from datasets_setup.py, which is shared with the other
        # -- C-ESM-EP options, which add their own keys (e.g. ENSO_ts_period)
        try:
            from env.environment import cprojects as climaf_projects
            # dictionary of the projects declared in CliMAF (by cproject, e.g. in my_projects.py):
            # project name -> cproject object, whose attribute facets lists the facets of the project
        except ImportError:
            climaf_projects = None
            # CliMAF version without env.environment: the projects and their facets are not checked
        # Keys of an PolarSeas_obs entry which are not CliMAF facets, but are used by PolarSeas
        polarseas_obs_keys = ['customname', 'frequency', 'ts_period', 'seas', 'obs_display', 'obs_period']
        # Facets that CliMAF gives to every project (cproject in climaf/classes.py)
        climaf_forced_facets = ['project', 'simulation', 'variable', 'period', 'domain']
        checked_obs = []
        for obs in Wobs:
            obs_project = obs.get('project')
            # None if the key 'project' is missing (e.g. misspelled)
            if climaf_projects is not None and obs_project in climaf_projects:
                obs_facets = climaf_projects[obs_project].facets
                # facets of the project declared in CliMAF, which always start with climaf_forced_facets
                # (added by cproject), followed by the facets given in its declaration (my_projects.py)
            else:
                obs_facets = climaf_forced_facets
                # no project, or project not declared in CliMAF: only the facets of every project
            # 1. Keys which are neither PolarSeas keys nor facets of the project (e.g. 'projet' or
            # 'custonname'): reported and removed, so that they are not sent to CliMAF
            for key in sorted(set(obs) - set(polarseas_obs_keys) - set(obs_facets)):
                # we compare the keys in the obs dictionary with the valid keys of PolarSeas_obs (which
                # are user inputs in params_PolarSeas.py) and with the valid facets of the project
                # the keys in obs which are not valid are then sorted by alphabetical order for the
                # loop to report the warning messages always in the same order (not guaranteed by set)
                report_failed_comput(message_warnings, "unknown key '%s' for %s in PolarSeas_obs "
                                     "(misspelled?), ignored" % (key, model_label_of(obs)))
                obs.pop(key)
                # We remove the invalid key
            # 2. No 'project' key: CliMAF would use its default project, which does not know the
            # files of this observation
            if obs_project is None:
                report_failed_comput(message_warnings, "observation %s has no 'project' key in "
                                     "PolarSeas_obs (misspelled?), not plotted" % model_label_of(obs))
                continue
            # 3. Project not declared in CliMAF (e.g. misspelled, or missing in my_projects.py)
            if climaf_projects is not None and obs_project not in climaf_projects:
                report_failed_comput(message_warnings, "project '%s' of %s in PolarSeas_obs is not "
                                     "declared in CliMAF (see my_projects.py), not plotted"
                                     % (obs_project, model_label_of(obs)))
                continue
            checked_obs.append(obs)
        Wobs = checked_obs
        # Only the observations which passed the checks are kept
        # -- How each observation is plotted (see PolarSeas_obs_display/PolarSeas_obs_period
        # -- in params_PolarSeas.py, overridden by 'obs_display'/'obs_period' in each obs
        # -- dictionary of PolarSeas_obs)
        default_obs_display = PolarSeas_obs_display if 'PolarSeas_obs_display' in dir() else 'real'
        default_obs_period = PolarSeas_obs_period if 'PolarSeas_obs_period' in dir() else 'sim'
        obs_settings = dict()  # obs label -> (obs_display, obs_period)
        obs_seas = dict()  # obs label -> list of the seas it covers (key 'seas'), None for all the seas
        for obs in Wobs:
            obs_seas[model_label_of(obs)] = obs.pop('seas', None)
            # 'seas' is removed from the obs dictionary, which is sent to CliMAF (see below)
            # what was in 'seas' is stored in obs_seas under the label of the observation (its
            # customname, or its project) as key
            # if there was no 'seas' entry, None is assigned to this label in obs_seas
            obs_display = obs.pop('obs_display', default_obs_display)
            obs_period = str(obs.pop('obs_period', default_obs_period))
            # obs_display and obs_period are stored in the obs_display and obs_period standalone variables
            # and simultaneously those keys are removed from the obs dictionary to be sent to CLIMAF
            if obs_display not in ('climato', 'real'):
                report_failed_comput(message_warnings, "obs_display '%s' for %s should be 'climato' "
                                     "or 'real', using 'real'" % (obs_display, model_label_of(obs)))
                obs_display = 'real'
            if obs_period not in ('full', 'sim') and not re.match(r'^\d{4}-\d{4}$', obs_period):
                report_failed_comput(message_warnings, "obs_period '%s' for %s should be 'full', 'sim' "
                                     "or 'YYYY-YYYY', using 'sim'" % (obs_period, model_label_of(obs)))
                obs_period = 'sim'
            obs_settings[model_label_of(obs)] = (obs_display, obs_period)
            # -- The full series of each observation is always read (ts_period='full'): it allows
            # -- a single cache to serve any comparison, whatever the period requested for plotting:
            # -- obs_period chooses which dates are plotted.
            # -- Another choice of ts_period would restrict the cache, which is recomputed only when
            # -- the series extends further in time: the earlier years would not come back if ts_period
            # -- were later set to 'full'
            if str(obs.get('ts_period', 'full')) != 'full':
                # .get captures the user choice for ts_period in obs dictionary, 'full' (second argument
                # of get) is the default when 'ts_period' is not set (it does not need to be set)
                report_failed_comput(message_warnings, "ts_period '%s' for %s ignored: the full series "
                                     "of the observations is always read, obs_period chooses the dates "
                                     "plotted" % (obs['ts_period'], model_label_of(obs)))
            obs['ts_period'] = 'full'
            # get_period_manager() (called below for every dataset) turns ts_period='full' into
            # period='*', i.e. every available date; here we force ts_period='full'
            obs.setdefault('frequency', 'monthly')
            # 'frequency' describes the data in the files: if not set by the user, we choose 'monthly'
            # since it is the only one handled for now. It is needed by get_period_manager(), which
            # reads ts_period for 'daily', 'monthly' or 'yearly' data. The check of the frequency
            # later will stop the atlas for 'daily' or 'yearly' with an error message.
        obs_labels = [model_label_of(obs) for obs in Wobs]
        sim_labels_all = [model_label_of(model) for model in Wmodels]
        # we keep the labels of all simulations to be able to check whether they appear twice or if their
        # customname matches one in obs_labels
        for label in obs_labels:
            if label in sim_labels_all:
                report_failed_comput(message_warnings, "observation %s has the same customname as a "
                                     "simulation; their settings and cache will be mixed up" % label)
        for label in sorted(set(sim_labels_all)):
            # set(sim_labels_all) removes duplicates, sorted gives a fixed order to the simulation
            # labels for clarity
            if sim_labels_all.count(label) > 1:
                # we count how many times label is in the sim_labels_all list
                # two simulations with the same label share the same settings (PolarSeas_gridfile,
                # PolarSeas_variable_names...) and the same cache files: one overwrites the other
                report_failed_comput(message_warnings, "%d simulations share the label %s in "
                                     "datasets_setup.py; give them different customnames, otherwise "
                                     "their settings and cache will be mixed up"
                                     % (sim_labels_all.count(label), label))
        Wdatasets = Wmodels + Wobs
        # -- Only monthly data are handled for now: daily and yearly data are not (seasonal means,
        # -- which keep only the seasons with all their months, and the check of the period covered
        # -- by the cache file, which reads the years in a monthly period, both expect monthly data):
        # -- unhandled_labels -> 'label (daily)' or 'label (yearly)' for these datasets, if any
        unhandled_labels = ['%s (%s)' % (model_label_of(model), unhandled_frequency(model))
                            for model in Wdatasets if unhandled_frequency(model)]
        # if 'daily' or 'yearly' / None results in if True / False

        # -- Find every distinct grid/mask actually needed by the simulations and
        # -- observations, then build/locate each of them (deduplicated by mask file)
        # -----------------------------------------------------------------------------------------
        grids_needed = dict()  # maskfile -> (gridfile, [label, ...]) -- one label per simulation
        # sharing this maskfile, in the order they are encountered in Wdatasets
        for model in Wdatasets:
            gridfile, maskfile, label = resolve_grid_and_mask(model)
            if gridfile is None:
                print("PolarSeas: no PolarSeas_gridfile/PolarSeas_maskfile entry for %s, skipping"
                      % label)
                continue
            if maskfile in grids_needed:
                grids_needed[maskfile][1].append(label)
            else:
                grids_needed[maskfile] = (gridfile, [label])

        available_masks = dict()  # maskfile -> (gridfile, [label, ...]), only those built/found
        for maskfile, (gridfile, labels) in grids_needed.items():
            if ensure_mask(gridfile, maskfile):
                available_masks[maskfile] = (gridfile, labels)
        # Build all required maskfiles only once thanks to the information stored in grids_needed
        # If maskfile properly built fill in available_masks

        # -- Get the list of seas from all the mask files: they should all describe the same
        # -- set of named seas (netcdf variable names, e.g. 'barentse'), discretized on
        # -- different grids; their 'long_name' attribute (e.g. 'Barents Sea') labels the sections.
        # -- A mask file provided by the user may however lack some seas (forgotten, misspelled):
        # -- available_seas is a list of the sea names of all the mask files (in the order they are
        # -- found, without duplicates).
        # -- The seas which are missing from each mask file will be reported below
        # -----------------------------------------------------------------------------------------
        available_seas = [] # List of all the seas found in at least one mask file
        sea_display_names = dict()  # sea -> its long_name (e.g. 'Barents Sea')
        seas_per_maskfile = dict()  # maskfile -> list of its seas
        label_seas_without_points = dict()  # label -> list of the seas without any point on its grid
        for maskfile, (gridfile, labels) in available_masks.items():
            # available_masks is a dictionary, its entries/keys are the complete path and filenames
            # of the available maskfiles, its values are the corresponding gridfile and list of labels
            # using that maskfile ; items allows to loop simultaneously on all those elements
            with xr.open_dataset(maskfile) as mask_ds:
                seas_per_maskfile[maskfile] = list(mask_ds.data_vars)
                # the list of variables of each mask file becomes a simple list of strings with its sea names
                for sea in mask_ds.data_vars:
                    if sea not in available_seas:
                        available_seas.append(sea)
                        # if they are not already in the available_seas list of seas, we add those
                        # seas to this list
                        sea_display_names[sea] = mask_ds[sea].attrs.get('long_name', sea)
                        # we get the long name for each new sea
                no_point_seas = [sea for sea in mask_ds.data_vars if not (mask_ds[sea] == 1).any()]
                # seas which have no point on the grid of this mask file, e.g. the Antarctic seas
                # on a grid covering the Arctic only, such as the cryosat or nsidc ones.
                # TODO: should I remove the seas with no points from the mask file ?
                for label in labels:
                    label_seas_without_points[label] = no_point_seas
                    # all the simulations/observations sharing this mask file share its seas without points
        #
        # -- A pole without <Arctic/Antarctic>_seas_list requires mask files containing the standard
        # -- seas of create_mask_regions.py (STANDARD_SEAS): a mask file containing none of them (e.g.
        # -- built by the user with other sea names) stops the atlas with an error message below
        # -----------------------------------------------------------------------------------------
        masks_without_standard_seas = []  # It stores a list of error messages about masks which do not
        # hold any of the standard seas whereas the Arctic_seas_list or Antarctic_seas_list has not been
        # provided. Ex : 'Arctic: maskfile (used by label, ...)' for each case
        required_seas_lists = []  # names of the parameters Arctic_seas_list, Antarctic_seas_list or both
        # that the user should provide so that we know which seas to plot since they are not standard
        for pole in poles:
            if pole_specs[pole]['seas_list'] is not None:
                continue
                # the user provided a list of seas for this pole: whether the mask file is computed here
                # or provided by the user, we check later whether the seas listed in
                # Arctic_seas_list or Antarctic_seas_list are in that mask file and warn the user
                # about any one which would be missing (misspelled or forgotten in the user's mask)
            for maskfile, (gridfile, labels) in available_masks.items():
                # available_masks is a dictionary, its entries/keys are the complete path and filenames
                # of the available maskfiles, its values are the corresponding gridfile and list of labels
                # using that maskfile ; items allows to loop simultaneously on all those elements
                # The list of seas was not provided by the user for this pole: we check that we can find
                # at least one sea of the standard list in the mask file (provided or not by the user)
                if set(STANDARD_SEAS[pole]) & set(seas_per_maskfile[maskfile]):
                    # & : intersection of the two sets, not empty if at least one standard sea of
                    # this pole is in the mask file
                    continue
                    # this mask file is fine, we go to the next one
                # Below this line, the mask file holds none of the standard seas of this pole
                masks_without_standard_seas.append('%s: %s (used by %s)' % (pole_specs[pole]['name'],
                                                                            maskfile, ', '.join(labels)))
                seas_list_name = pole_specs[pole]['name'] + '_seas_list'
                if seas_list_name not in required_seas_lists:
                    required_seas_lists.append(seas_list_name)

        if unhandled_labels:
            # if the list is not empty
            index += open_table()
            index += start_line('Error')
            index += "This atlas only handles monthly data for now; daily or yearly dataset(s): %s. " \
                     "Please use monthly data (frequency='monthly'), or contact virginie.guemas@meteo.fr " \
                     "to have daily or yearly data handled." % ', '.join(unhandled_labels)
            index += close_line() + close_table()
            print("PolarSeas: only monthly data handled for now, atlas not produced -> %s "
                  "(contact virginie.guemas@meteo.fr to have daily or yearly data handled)"
                  % ', '.join(unhandled_labels))

        elif not available_masks:
            index += open_table()
            index += start_line('Error')
            index += "No polar seas mask file could be found or built for any of the " \
                      "simulations or observations (see the job log for details)."
            index += close_line() + close_table()

        elif masks_without_standard_seas:
            index += open_table()
            index += start_line('Error')
            index += "Mask file(s) without any of the standard seas of create_mask_regions.py -> %s. " \
                     "For a mask file provided by the user, the list of the seas to plot is required: " \
                     "please give %s in params_PolarSeas.py." \
                     % ('; '.join(masks_without_standard_seas), ' and '.join(required_seas_lists))
            index += close_line() + close_table()
            print("PolarSeas: mask file(s) without any of the standard seas of create_mask_regions.py, "
                  "atlas not produced -> %s (please give %s in params_PolarSeas.py)"
                  % ('; '.join(masks_without_standard_seas), ' and '.join(required_seas_lists)))

        # Finally !!! We have everything we need to run the actual diagnostics
        # --------------------------------------------------------------------------------------------
        else:
            # -- When both poles are requested, links to the Arctic and Antarctic parts of the page
            # -- (anchors pole_<north/south>, set before each part below)
            if len(poles) > 1:
                pole_links = ' | '.join('<a href="#pole_%s">%s</a>' % (pole, pole_specs[pole]['name'])
                                        for pole in poles)
                index += '<p style="text-align:center; font-size:150%">Poles: ' + pole_links + '</p>\n'

            # -- Determine which seas to plot for each pole according to params_PolarSeas.py:
            # -- <Arctic/Antarctic>_seas_list, or, if not provided, the standard seas of this pole
            # -- (STANDARD_SEAS) found in the mask files
            # -----------------------------------------------------------------------------------------
            seas_per_pole = dict()  # pole -> list of its seas to plot, found in at least one mask file
            seas = []  # seas to plot, all poles together
            for pole in poles:
                seas_list = pole_specs[pole]['seas_list']
                if seas_list is None:
                    seas_per_pole[pole] = [sea for sea in STANDARD_SEAS[pole] if sea in available_seas]
                    # every mask file contains at least one of them (checked above, the atlas stops
                    # otherwise); a standard sea missing from some mask files is reported later
                    print("PolarSeas: standard %s seas found in the mask files (no %s_seas_list): %s"
                          % (pole_specs[pole]['name'], pole_specs[pole]['name'], ", ".join(seas_per_pole[pole])))
                else:
                    seas_per_pole[pole] = [sea for sea in seas_list if sea in available_seas]
                    missing_seas = [sea for sea in seas_list if sea not in available_seas]
                    if missing_seas:
                        report_failed_comput(message_warnings, "seas %s of %s_seas_list not found in any mask "
                                             "file, not plotted (available seas: %s)"
                                             % (", ".join(missing_seas), pole_specs[pole]['name'],
                                                ", ".join(available_seas)))
                seas += [sea for sea in seas_per_pole[pole] if sea not in seas]
                # a sea given in both lists is checked only once below

            # -- Seas to be plotted missing from a mask file: the simulations/observations using it are
            # -- not plotted in these seas (only those which should be plotted there are listed: an
            # -- observation whose key 'seas' already leaves out that sea is not concerned)
            # -----------------------------------------------------------------------------------------
            for maskfile, (gridfile, labels) in available_masks.items():
                # We loop simultaneously on the list of maskfiles and each grid file and set of labels
                # it is used by.
                for sea in seas:
                    # seas is the list of seas to be plotted for one or both poles:
                    # those of <Arctic/Antarctic>_seas_list found in at least one mask file, or, without
                    # such a list, the standard seas of the pole (STANDARD_SEAS) found in at least one
                    # mask file
                    if sea in seas_per_maskfile[maskfile]:
                              # maskfile -> list of its seas
                        continue
                    # Below this line, sea is missing from this maskfile, which is used by the
                    # simulations/observations designated by labels, a list of models/observations
                    concerned_labels = [label for label in labels if covers_sea(obs_seas, label, sea)]
                    # covers_sea returns True for all seas of a simulation and True only for seas covered
                    # by an observational product
                    if concerned_labels:
                        # concerned_labels lists all the labels for which the maskfile has no mask for this
                        # sea except those labels which are not expected to have data in that sea
                        # (observations whose key 'seas' in PolarSeas_obs leaves out that sea)
                        report_failed_comput(message_warnings, "sea %s not found in the mask file %s, used by "
                                             "%s: not plotted in this sea" % (sea, maskfile,
                                                                              ", ".join(concerned_labels)))
            # -- Seas of the key 'seas' of an observation (PolarSeas_obs) which do not exist in any
            # -- mask file (e.g. misspelled): this observation would never be plotted in that sea
            for obs_label, seas_of_obs in obs_seas.items():
                # obs_seas is a dictionary holding the list of seas where obs should be plotted
                # (seas_of_obs) for each observational dataset - the obs_label customname is the key
                unknown_seas = [sea for sea in (seas_of_obs or []) if sea not in available_seas]
                # if obs_label has a seas_of_obs list of seas in PolarSeas_obs, we loop over this list
                # if it has none (None), we replace it with an empty list to loop on nothing.
                # Each sea of that list which is not in the available_seas (the seas of all the
                # mask files), is added to unknown_seas
                if unknown_seas:
                    report_failed_comput(message_warnings, "seas %s of the key 'seas' of %s in PolarSeas_obs "
                                         "not found in any mask file (available seas: %s)"
                                         % (", ".join(unknown_seas), obs_label, ", ".join(available_seas)))

            def plotted_in_sea(label, sea):
                """True if the simulation/observation designated by label is expected to have data in sea:
                not left out by the key 'seas' of its PolarSeas_obs entry (covers_sea) and with at least
                one point of sea on its grid (not in label_seas_without_points)."""
                # label_seas_without_points was built earlier as a dictionary matching for each simulation or
                # observation label, the list of seas for which there is no point on its grid (an Antarctic sea
                # for an Arctic product), when we call this dictionary, we use [] as a default for labels which
                # have no entry/keys (simulations/observations without any mask file)
                # covers_sea returns True for all seas of a simulation and True only for seas covered
                # by an observational product
                return covers_sea(obs_seas, label, sea) and sea not in label_seas_without_points.get(label, [])

            # ==> -- For each model/variable, reuse the cached per-sea time series from
            # ==> -- PolarSeas_cache_dir if it already covers the simulation's latest
            # ==> -- available year and holds all the seas of its mask file, otherwise
            # ==> -- (re-)compute it with comp_seaiceindex.py and update the cache
            # -----------------------------------------------------------------------------------------
            seaindex_files = dict()
            # seaindex_files is defined to contain the file names holding the sea ice extent / volume
            # organized by simulation and variable
            model_labels = [] # list of model and observations labels (i.e. customnames by default)
            #
            # SEA_ICE_VARIABLES = ['sic', 'sit'] -- these are not necessarily the actual
            # netcdf variable name in the netcdf files that varies by simulation (e.g. N3CPL's volume
            # variable is 'sivolu', not 'sit') and is looked up below in PolarSeas_variable_names
            # (params_PolarSeas.py), a dict-of-dicts keyed by simulation then by ('sit'/'sic').
            for variable in SEA_ICE_VARIABLES:
                seaindex_files[variable] = dict()
                # Wdatasets is a list of dictionaries holding information set in datasetsetup.py
                # (simulations) followed by those set in PolarSeas_obs (observations)
                for model in Wdatasets:
                    wmodel = model.copy()
                    model_label = model_label_of(wmodel)
                    if model_label not in model_labels:
                        model_labels.append(model_label)
                        # model_labels holds all the labels of all models and observations

                    # -- Netcdf variable name(s) to find in output files for this simulation/variable:
                    # -- a single name (e.g. 'sivolu') or a list of names whose product is used
                    # -- (e.g. ['sithic', 'siconc'] : thickness of the ice x concentration)
                    # -----------------------------------------------------------------------------------------
                    real_variable = PolarSeas_variable_names.get(model_label, dict()).get(variable)
                    if real_variable is None:
                        message = "no PolarSeas_variable_names entry for %s / %s, skipping" % (model_label, variable)
                        if model_label in obs_labels:
                            # normal for an observation which does not provide this variable
                            # (e.g. no thickness in a concentration product): log only
                            print("PolarSeas: " + message)
                        else:
                            report_failed_comput(message_failed_comput, message)
                            # we report in the log and on the atlas page that the variable is not declared
                            # in PolarSeas_variable_names
                        continue
                        # We skip to next model/obs here if variable not declared in params_PolarSeas.py

                    # List of the netcdf variable names, with a single element if there is no product
                    real_variables = [real_variable] if isinstance(real_variable, str) else list(real_variable)
                    # Text used only in the messages, e.g. 'sithic x siconc'
                    real_variable_text = ' x '.join(real_variables)

                    # Climaf needs the variable to find the input netcdf files: the period is
                    # resolved below for the first variable, and used for all the variables of a product
                    wmodel.update(dict(variable=real_variables[0]))
                    # -- get_period_manager() with diag='ts' is what actually
                    # -- resolves ts_period into a concrete 'period' (date1-date2) usable by ds()
                    # -- period is included in the wmodel dictionary by the following line
                    try:
                        wmodel = get_period_manager(wmodel, diag='ts')
                    except Exception as e:
                        # -- e.g. CliMAF error 'Periods with holes are not handled' for a series
                        # -- with missing files: this simulation/observation is skipped instead
                        # -- of stopping the whole atlas
                        report_failed_comput(message_failed_comput, "files not usable for %s / %s (variable %s), "
                                             "skipping -> %s" % (model_label, variable, real_variable_text, e))
                        continue

                    # -- when it finds no file for a variable/simulation, get_period_manager()
                    # -- prints 'Error in get_period_manager => No File found for ...'
                    # -- and leaves 'period' unset)
                    if 'period' not in wmodel:
                        report_failed_comput(message_failed_comput, "no data found for %s / %s (variable %s), skipping"
                                             % (model_label, variable, real_variable_text))
                        # We report in the logs and on the atlas page the missing data
                        continue
                        # We skip to next model/obs here if period is not available = no input data found

                    # -- Grid and matching sea mask for this simulation or observation
                    gridfile, maskfile, label = resolve_grid_and_mask(wmodel)

                    # Build a name for the output files (sea ice volume and sea ice extent)
                    cache_label = CACHE_VARIABLE_LABELS[variable]
                    cache_file = os.path.join(PolarSeas_cache_dir, sanitize(model_label), cache_label + '.nc')
                    # Finding the last simulation/observation year both in the input and output files
                    simulation_latest_year = latest_year_of_wmodel(wmodel)
                    cache_latest_year = latest_year_in_ncfile(cache_file)
                    up_to_date = (cache_latest_year is not None and simulation_latest_year is not None
                                  and cache_latest_year >= simulation_latest_year
                                  and set(seas_per_maskfile.get(maskfile, [])) <= seas_in_ncfile(cache_file))
                    # The output sea ice index file does not need to be updated if it covers the latest
                    # year and holds all the seas of the mask file (a new mask file with other sea names
                    # requires a new computation)

                    if up_to_date:
                        seaindex_files[variable][model_label] = cache_file
                        continue
                        # Here we skip to the next model/obs because we do not need to update the diagnostics

                    if gridfile is None:
                        report_failed_comput(message_failed_comput, "no PolarSeas_gridfile/PolarSeas_maskfile entry "
                                             "for %s, skipping" % model_label)
                        continue
                    if not os.path.exists(gridfile):
                        report_failed_comput(message_failed_comput, "grid file not found for %s -> %s"
                                             % (model_label, gridfile))
                        continue
                    if maskfile not in available_masks:
                        report_failed_comput(message_failed_comput, "no sea mask available for %s (mask %s), skipping"
                                             % (model_label, maskfile))
                        continue

                    try:
                        # Name of the sea ice concentration of this simulation/observation, to
                        # detect below whether it is published as a percentage
                        sic_name = PolarSeas_variable_names.get(model_label, dict()).get('sic')
                        datafiles = [] # datafiles is a list of complete paths to single files
                        # containing one variable for the whole period for each variable in
                        # the list real_variables
                        scales = [] # scales is a list of factors to be applied to the list of variables
                        # used in the product to obtain the diagnostics; actually mostly 1, scale is
                        # 0.01 only when we have a sea ice concentration as percentage, either on
                        # its own, or to be multiplied by the thickness to obtain a sea ice volume
                        for real_name in real_variables:
                            # Gather in dataset dat all informations about model read in datasetup.py
                            # or in PolarSeas_obs for the observations together with
                            # the period of the netcdf files computed by get_period_manager
                            dat = ds(**dict(wmodel, variable=real_name))
                            # variable is set to real_name (same value as before get_period_manager
                            # for the first variable, replaced for the next ones of a product)
                            # -- No time averaging here (e.g. ccdo yearmean), which would average
                            # -- whatever months are present in each year: comp_seaiceindex.py works
                            # -- on the monthly fields, and seasonal means are computed when plotting,
                            # -- from complete seasons only (see seasonal_mean_complete_years)
                            datafile = cfile(dat)
                            # -- cfile is a CLIMAF function that gathers all the input file into a
                            # -- single one containing only the variable and period of interest
                            # -- datafile is the complete path to this output file
                            datafiles.append(datafile)

                            # -- in case sea ice concentration is published as a percentage (0-100),
                            # -- comp_seaiceindex.py turns it into a fraction (0-1) with --scale 0.01
                            # -- (also when the concentration is part of a product, e.g. sithic x siconc)
                            if real_name == sic_name:
                                scales.append(percent_scale(datafile, real_name, chunk_time))
                                # percent_scale is a function which checks whether the maximum of the
                                # field is above 1.5. If so, it considers it to be a percentage instead
                                # of a fraction and returns a scale of 0.01 (1 if it is already a fraction)
                            else:
                                scales.append(1.)

                        # Create a cache directory to hold the sea ice index output files if not there
                        if not os.path.isdir(os.path.dirname(cache_file)):
                            os.makedirs(os.path.dirname(cache_file))

                        # *list unpacks the list: e.g. '--var', *['sithic', 'siconc'] gives
                        # '--var', 'sithic', 'siconc'
                        cmd = ['python3', comp_seaiceindex_script,
                               '--data', *datafiles,
                               '--var', *real_variables,
                               '--scale', *[str(scale) for scale in scales],
                               '--mask', maskfile,
                               '--grid', gridfile,
                               '--dxvar', PolarSeas_dxvar,
                               '--dyvar', PolarSeas_dyvar,
                               '--meanORsum', 'sum',
                               '--out', cache_file]
                        if chunk_time:
                            cmd += ['--chunk_time', str(chunk_time)]
                        if len(real_variables) > 1:
                            # Product (e.g. sithic x siconc): no ice volume (0) where the
                            # concentration is 0, even if the thickness is not defined (NaN) there
                            cmd += ['--zero_if_any_zero']
                        if variable == 'sic':
                            # Sea ice extent: area of the grid cells where the concentration (as a
                            # fraction, after --scale) reaches extent_threshold (0.15 by default)
                            cmd += ['--threshold', str(extent_threshold)]
                        # -- Output captured (and echoed to the log) to keep its 'missing values'
                        # -- warnings next to the cache file, so that they are shown on the atlas
                        # -- page also when the cache is reused later
                        result = subprocess.run(cmd, capture_output=True, text=True)
                        print(result.stdout + result.stderr)
                        # print sends to the log; check_returncode raises a CalledProcessError if
                        # comp_seaiceindex.py failed (non-zero exit status), caught below as e
                        result.check_returncode()
                        # send each error message occcurence of SEA_WARNING_PATTERN to the
                        # text file stored next to the cache file
                        write_sea_warnings(cache_file, result.stderr)
                        # cache_file is stored in the seaindex_files dictionary
                        seaindex_files[variable][model_label] = cache_file
                    except subprocess.CalledProcessError as e:
                        # we first tackle potential errors within comp_seaiceindex.py execution
                        # if there is an error, the script stops with sys.exit('message')
                        # we aim at capturing that message in the last line of its standard error
                        # (e.g. 'Variable sivolu missing from input file ...',
                        # 'dxvar missing from input file' for a wrong PolarSeas_dxvar)
                        stderr_lines = [line for line in (e.stderr or '').splitlines() if line.strip()]
                        # if e.stderr is None (standard error not captured), we use '' to be able to split it
                        # we split the content of e.stderr in lines and remove empty ones
                        reason = stderr_lines[-1] if stderr_lines else str(e)
                        # we capture the last line if there is one
                        # if e.stderr was empty (script killed by SIGKILL, segmentation fault...), we use
                        # str(e) instead, which gives the signal or the non-zero exit status
                        report_failed_comput(message_failed_comput, "failed to compute %s (variable %s) for %s "
                                             "-> comp_seaiceindex.py: %s"
                                             % (variable, real_variable_text, model_label, reason))
                    except Exception as e:
                        # we second tackle potential errors which would not be due to comp_seaiceindex.py
                        # (getting the correct variable and period through CLIMAF, creating the output
                        # directory, reading the variable)
                        report_failed_comput(message_failed_comput, "failed to compute %s (variable %s) for %s -> %s"
                                             % (variable, real_variable_text, model_label, e))

            # ==> -- Monthly plots ('monthly' in PolarSeas_seasons) use the dates of the files as x
            # ==> -- values: dates in a non-standard calendar (e.g. noleap, 360_day) are cftime objects,
            # ==> -- which matplotlib only plots with the nc-time-axis package, and cannot mix with
            # ==> -- standard dates (i.e. in another simulation, or an observation with obs_display =
            # ==> -- 'real'). Warn in the log and the atlas page if any dataset uses such a calendar
            # ==> -- (seasonal means use integer years and are not concerned)
            # -----------------------------------------------------------------------------------------
            if any(season_month_list is None for (season_label, season_month_list) in season_specs):
                # a season_month_list None means monthly data to be plotted
                non_standard_calendars = dict()  # label -> calendar
                for variable, cache_file_per_dataset in seaindex_files.items():
                    # variable : sic/sit
                    # cache_file_per_dataset : {simulation/observation label: its cache file} for this variable
                    for model_label, cache_file in cache_file_per_dataset.items():
                        if model_label in non_standard_calendars or not os.path.exists(cache_file):
                        # this model/obs is already known to have a non-standard calendar
                        # or we can not check its calendar because we do not have any cache_file
                            continue
                        with xr.open_dataset(cache_file) as cached:
                            first_var = next(iter(cached.data_vars), None)
                            if first_var is None:
                                continue
                            dates = cached[cached[first_var].dims[0]]
                            # dates contain the time axis of this cache_file
                            if not np.issubdtype(dates.dtype, np.datetime64):
                                # If the type of time-axis is not datetime64, we get in the time axis which
                                # type it is (360_day, no_leap, ...)
                                non_standard_calendars[model_label] = dates.encoding.get('calendar', 'non-standard')
                                # We store that information to be printed below.
                if non_standard_calendars:
                    # If non_standard_calendars is not empty, we will write a message on the html page because
                    # we can not mix monthly values for that experiment / observation with datetime64 time axes
                    # of other experiments on the same figure.
                    calendars_text = ', '.join('%s (%s)' % (label, calendar)
                                               for label, calendar in non_standard_calendars.items())
                    # calendars_text = label1 (calendar1)
                    # or calendars_text = label1 (calendar1), label2 (calendar2), label3 (calendar3)
                    # with any number of label (calendar)
                    message = "Monthly plots ('monthly' in PolarSeas_seasons) with a non-standard calendar: " + \
                              calendars_text + ". Plotting these dates needs the nc-time-axis package, " \
                              "and fails if they are mixed with standard dates (other simulations, " \
                              "observations with obs_display = 'real'): use a season such " \
                              "as 'ANM' instead."
                    print("PolarSeas: WARNING - " + message)
                    index += open_table()
                    index += start_line('<font color="red">Warning - ' + message + '</font>')
                    index += close_line() + close_table()

            # ==> -- Error messages explaining why sea ice extent/volume could not be computed for one
            # ==> -- or more simulations or observations (these are also printed in the log)
            # -----------------------------------------------------------------------------------------
            if message_warnings:
                index += open_table()
                index += start_line('<font color="red">Warning - ' +
                                    '<br>Warning - '.join(message_warnings) + '</font>')
                index += close_line() + close_table()
            if message_failed_comput:
                index += open_table()
                index += start_line('<font color="red">Not computed - ' +
                                    '<br>Not computed - '.join(message_failed_comput) + '</font>')
                index += close_line() + close_table()

            # ==> -- For each season, build one table row per sea; for each sea, one plot for the ice
            # ==> -- extent (sic) and one for the ice volume (sit), showing all the simulations and
            # ==> -- observations
            # -----------------------------------------------------------------------------------------
            variable_plot_specs = {
                'sic': dict(title='Sea ice extent',
                            ylabel='Sea ice extent (Millions km2)'),
                'sit': dict(title='Sea ice volume',
                            ylabel='Sea ice volume (Thousand km3)'),
            }
            warnings_per_sea = dict()
            # sea -> [ (model_label, variable, 'model_label (diagnostics): message', is_missing_values), ...]
            # Warning messages about missing data are reorganized to be gathered per sea
            # instead of per variable and experiment/observation (initially in a text file
            # next to each cache_file). model_label and variable are kept to show, for each
            # season, only the warnings of the simulations/observations and variable plotted
            # in that season.
            # is_missing_values is True for the messages of comp_seaiceindex.py about missing
            # values; we need that information because those messages and only those are
            # completed by the period over which the number of missing values was counted
            # is_missing_values is False for the messages about repeated dates in input files
            dataset_periods = dict()
            # (model_label, variable) -> 'first year-last year' of its cache file: the missing
            # values reported by comp_seaiceindex.py are counted over all the months of this period
            for variable, cache_file_per_dataset in seaindex_files.items():
                # variable : sic/sit
                # cache_file_per_dataset : {simulation/observation label: its cache file} for this variable
                for model_label, cache_file in cache_file_per_dataset.items():
                    for warned_sea, message in read_sea_warnings(cache_file).items():
                        if not plotted_in_sea(model_label, warned_sea):
                            continue
                            # no warning for a sea where the user already stated that this
                            # observation is not available through the seas key in PolarSeas_obs,
                            # nor for a sea without any point on the grid of this dataset
                        # For this set of variable and experiment/observation, if we have a warning
                        # message about the sea warned_sea, we append it to previous messages for
                        # this warned sea (to nothing if there was none before)
                        warnings_per_sea.setdefault(warned_sea, []).append(
                            # if there was no previous message, set default creates an empty entry
                            # for warned_sea in the warning_per_sea dictionary
                            # warnings_per_sea is a dictionary which looks like :
                            # 'sea' : [ (model_label, variable, message, True),
                            #           (model_label, variable, message, False) ...]
                            (model_label, variable,
                             '%s (%s): %s' % (model_label, variable_plot_specs.get(variable, dict(title='unknown diagnostics'))['title'], message),
                             True))
                            # (variable missing from variable_plot_specs -> 'unknown diagnostics')
                            # The final message to be printed below the sea title will be :
                            # model_label (Sea ice extent) : warning message about missing values
                            # model_label (Sea ice volume) : warning message about missing values
                            # etc ... for any number of model_label which has missing values in this sea
                    # -- Repeated dates (overlapping input files) are removed silently before plotting
                    # -- when their values are identical; when they differ, the input files hold two
                    # -- different versions of the series and we add a warning below the sea title
                    if not os.path.exists(cache_file):
                        # if the cachefile is not there, we go to next model or observation for this variable
                        continue
                    with xr.open_dataset(cache_file) as cached:
                        first_var = list(cached.data_vars)[0]
                        # first sea of the cache file (one netcdf variable per sea, all on the same time axis)
                        cached_years = cached[cached[first_var].dims[0]].dt.year
                        # dims[0] should be the time dimension
                        # cached_years should be years in the cache file (repeated as we have monthly data)
                        dataset_periods[(model_label, variable)] = '%d-%d' % (int(cached_years.min()),
                                                                              int(cached_years.max()))
                        # we store that information to print it with a message about missing values
                        for sea in cached.data_vars:
                            da, n_removed, identical = without_duplicate_dates(cached[sea].load())
                            # The without_duplicate_dates applied on the cache file checks for this sea
                            # whether there are any duplication of values for the same dates and returns
                            # the number of duplicates if there are any (n_removed) together with
                            # a True/False flag if both values are the same / different for the same dates
                            if n_removed and not identical and plotted_in_sea(model_label, sea):
                                # We found two different values for one or more dates
                                warnings_per_sea.setdefault(sea, []).append(
                                    (model_label, variable,
                                     '%s (%s): %d repeated dates with different values, first value kept'
                                     % (model_label, variable_plot_specs.get(variable, dict(title='unknown diagnostics'))['title'],
                                        n_removed),
                                     False))
            # -- comp_seaiceindex.py stores, as an attribute of each sea in its output file
            # -- (SEA_AREA_ATTRIBUTE), the total area of the sea on the grid of that
            # -- simulation/observation.
            # -- The sea areas depend only on the grid and sea mask: they are listed once per group
            # -- of simulations/observations sharing the same mask file
            # -- available_masks contain : { maskfile : (gridfile, group_of_labels) , ... }, one entry
            # -- per group of simulations/observations sharing the same grid and mask
            area_label_groups = [labels for (gridfile, labels) in available_masks.values()]
            # -- area_label_groups is a list of lists of labels using the same mask (hence the same grid)
            for pole in poles:
                # -- One part of the page per pole (anchor pole_<north/south>, reached from the links at
                # -- the top of the page with both poles): title, maps of the seas, links to the seasons,
                # -- then one section per season
                pole_name = pole_specs[pole]['name']
                # 'Arctic' or 'Antarctic'
                index += '<a id="pole_%s"></a>\n' % pole
                index += '<h1 style="text-align:center; font-size:400%%">%s seas</h1>\n' % pole_name
                #
                # -- Plot of the seas geometry of this pole, one per distinct grid (not one per
                # -- simulation: the label already lists every simulation sharing that grid)
                # -----------------------------------------------------------------------------------------
                index += open_table()
                index += start_line('%s seas' % pole_name)
                for maskfile, (gridfile, shared_labels) in available_masks.items():
                    # No map for a grid without any point in the seas of this pole (e.g. the
                    # Antarctic map of an Arctic product such as nsidc_cdr_v6 or cryosat2).
                    # shared_labels[0] is enough for the test below since all the labels of a
                    # group share the same mask file
                    if all(sea in label_seas_without_points.get(shared_labels[0], []) for sea in seas_per_pole[pole]):
                        # label_seas_without_points = dictionary :
                        #       label -> list of the seas without any point on its grid
                        continue  # we skip to the next maskfile since none of the seas of this pole has
                                  # any point on its grid
                    if list_check_masks_seas(maskfile, pole) == []:
                        continue  # we also skip to the next maskfile when the current mask file
                                  # holds none of the seas of <pole_name>_seas_list
                                  # (the map would only show the unclassified ocean)
                    combined_label = ', '.join(shared_labels)
                    png = plot_seas_map(gridfile, maskfile, combined_label, pole)
                    if png:
                        index += cell(combined_label, png, thumbnail=thumbN_size, hover=hover,
                                      **alternative_dir)
                    # Options thumbnail, hover, alternative_dir set globally in C-ESM-EP, check those in
                    # case of issues with the plotting on the html
                index += close_line() + close_table()
                #
                # -- Links to the sections of this pole holding the figures of each season
                # -- (anchors <pole>_<season label>, set before each season section below)
                season_links = ' | '.join('<a href="#%s_%s">%s</a>' % (pole, sanitize(season_label), season_label)
                                          for (season_label, season_month_list) in season_specs)
                index += '<p style="text-align:center; font-size:150%">Seasons: ' + season_links + '</p>\n'

                for season_label, season_month_list in season_specs:
                    # -- One section per season, with an anchor reached from the links below the maps
                    # -- of the seas; season_label and season_month_list are used below by the plots
                    season_title = 'Monthly' if season_month_list is None else season_label
                    index += '<a id="%s_%s"></a>\n' % (pole, sanitize(season_label))
                    index += '<h2 style="text-align:center; font-size:300%%">%s - %s</h2>\n' \
                             % (pole_name, season_title)
                    index += open_table()
                    for sea in seas_per_pole[pole]:
                        sea_name = sea_display_names.get(sea, sea)
                        # If sea_display_names is not defined for sea, sea_name is sea
                        # The long_name attributes of seas were gathered earlier in sea_display_names
                        title = sea_name + '<br><span style="font-size:70%">Sea area (Thousand km2): ' + \
                            sea_areas_text(sea, [labels for labels in area_label_groups
                                                 if sea not in label_seas_without_points.get(labels[0], [])],
                                           seaindex_files) + '</span>'
                            # sea_areas_text is a function defined earlier which returns a line with
                            # group of model_labels : area_of_the_sea; group of model_labels : area_of_the_sea, etc ...
                            # The groups sharing a grid without any point of this sea are left out (their
                            # area would be 0); labels[0] is enough since all the labels of a group share
                            # the same mask file
                        row_cells = ''
                        # row_cells is the html code containing the cells (figures) of this sea which are added to
                        # the page after the title, once we know which datasets are plotted in this season
                        plotted = set()
                        # plotted : set of (model_label, variable) actually plotted for this sea and season,
                        # to show only their warnings below the title and not the warnings about datasets
                        # and variables which are not plotted (e.g. no warning about CryoSat-2,
                        # observed in winter only, in the ANM or MJJASO sections where it is not plotted)
                        # we use a set instead of a list because membership tests are quicker and
                        # duplicates are automatically dropped in sets
                        for variable, plot_specs in variable_plot_specs.items():
                            # variable : sic/sit
                            # plot_specs : dictionary holding the plot title and ylabel for this variable

                            # -- Gather the data available for this sea/variable first, so we know
                            # -- which simulations (if any) are missing before deciding whether to
                            # -- plot the available ones or to report an error instead
                            # -----------------------------------------------------------------------------------------
                            curves = []  # list of tuples (model_label, time_values, data_values) containing
                                         # the model label and the x and y values to be plotted for each simulation
                                         # which actually has data to be plotted
                            obs_series = dict()  # a dictionary holding for each obs label a DataArray with the
                                         # monthly data for this observational dataset if the sea is in its cache file
                            present_labels = [] # only the labels of the models or obs which have data for this sea
                            for model_label, outfile in seaindex_files.get(variable, dict()).items():
                                # if variable is not in seaindex_files, empty dictionary so we do not
                                # go through this loop
                                # if variable is in seaindex_files, we loop through the list of (model_label, cachefile)
                                # for this variable
                                if not os.path.exists(outfile):
                                    continue
                                # if the cachefile is not there, we go to next model or observation for this variable
                                if not plotted_in_sea(model_label, sea):
                                    continue
                                # observation restricted to other seas (key 'seas' in PolarSeas_obs), or
                                # simulation/observation without any point of this sea on its grid: not plotted here
                                with xr.open_dataset(outfile) as out_ds:
                                    if sea not in out_ds.data_vars:
                                        continue
                                    # if we do not have any data for this sea for this model we go to next model or obs
                                    da = out_ds[sea].load()
                                # -- The file out_ds is closed here: da is loaded in RAM, we no longer need out_ds
                                da = without_duplicate_dates(da)[0]
                                # -- We remove duplicated dates/values in da because those repeated dates would trick
                                # -- the seasonal_mean_complete_years function into considering seasons as incomplete because
                                # -- it checks that the number of expected months in a season is indeed there
                                # -- only the first value for each date is kept (a warning was set above, below the
                                # -- sea title, if the repeated values were different)
                                da = da / 1e12
                                # -- sea ice extent (m^2 -> millions km^2) or volume (m^3 ->
                                # -- thousand km^3), to match the plot's ylabel; purely local
                                # -- to this plot, the cache file on disk is left untouched
                                if model_label in obs_labels:
                                    # All observational data have been treated as model data and their cachefile are also
                                    # stored in seaindex_files so that if model_label is actually an obs_label, da needs
                                    # to be stored in the obs_series dictionary with the obs_label as key and not in the
                                    # curve list which is for model/experiment data
                                    obs_series[model_label] = da
                                else:
                                    # -- Seasonal means of complete seasons only (PolarSeas_seasons in params_PolarSeas.py)
                                    time_values, data_values = plotted_series(da, season_month_list)
                                    # We obtain a tuple containing a numpy array of integer years if we computed a seasonal
                                    # mean (using only season with no missing data inside the season) as first element
                                    # and the corresponding seasonal means as second element
                                    # If no seasonal mean was requested (season_month_list = None), the tuple contains
                                    # a numpy array of datetime64 or cftime monthly dates and the corresponding monthly values
                                    curves.append((model_label, time_values, data_values))
                                    # curves is a list of tuples in which we add the tuple holding this model_label,
                                    # its time_values to be plotted along x, its data_values to be plotted along y
                                present_labels.append(model_label)
                                # only the labels of the model or observations that have data for this sea

                            # -- Observations: either their actual dates within obs_period ('real'), or their
                            # -- climatology over obs_period repeated along the simulation dates ('climato').
                            # -- Without any simulation to follow, observations will be plotted in 'real' mode
                            # -- within obs_period
                            # -----------------------------------------------------------------------------------------
                            obs_curves = []  # a list of tuples : (obs label, legend label, time_values, data_values)
                            sim_times = None
                            if curves:
                                # If we do have model data for this sea, sim_times contains all the dates covered by
                                # all the simulations of all models/experiments without duplicate
                                sim_times = np.unique(np.concatenate([time_values for (mod_lab, time_values, data) in curves]))
                            for obs_label, da in obs_series.items():
                                # If we do have observations to plot, we loop over those observational datasets
                                obs_display, obs_period = obs_settings[obs_label]
                                # We get back the information stored earlier in obs_settings :
                                # real / climato
                                # full / sim / YYYY-YYYY
                                if obs_period == 'sim':
                                    # -- From the first to the last year of the simulations for this diagnostics
                                    # -- ('full' if there is no simulation to follow)
                                    if sim_times is None:
                                        obs_period = 'full'
                                    else:
                                        sim_years = sim_times if season_month_list \
                                            else xr.DataArray(sim_times, dims='doesnotmatter').dt.year.values
                                        # We only create a DataArray to use the dt.year.values and extract the year of each date
                                        obs_period = '%d-%d' % (sim_years.min(), sim_years.max())
                                        # For option 'sim', we build an obs_period covering all the years of all the simulations
                                if obs_display == 'real' or sim_times is None:
                                    # If we do not have any sim_times (no simulation available to be plotted), we plot in mode 'real'
                                    # -- Only the points within obs_period (every point if 'full')
                                    time_values, data_values = plotted_series(da, season_month_list, obs_period)
                                    # We obtain a tuple containing a numpy array of integer years if we computed a seasonal
                                    # mean (using only season with no missing data inside the season) as first element
                                    # and the corresponding seasonal means as second element
                                    # If no seasonal mean was requested (season_month_list = None), the tuple contains
                                    # a numpy array of datetime64 or cftime monthly dates and the corresponding monthly values
                                    # If obs_period is 'full', the whole time series is output, if a period is provided
                                    # with YYYY-YYYY, only this period is output
                                    if len(time_values) == 0:
                                        print("PolarSeas: no %s data within obs_period %s for %s, not plotted"
                                              % (obs_label, obs_period, sea))
                                        continue
                                    obs_curves.append((obs_label, obs_label, time_values, data_values))
                                    # We include in the obs_curves list a new tuple with (obs_customname,
                                    # obs_legend, x data to be plotted, y data to be plotted)
                                else:
                                    clim = obs_climatology_curve(da, obs_period, season_month_list, sim_times)
                                    # obs_climatology_curve computes a climatology of the DataArray da over the
                                    # obs_period period and repeats it along the sim_times time axis : a single
                                    # value for seasonal mean, a 12-month cycle for monthly means.
                                    # The months within the season are passed through season_month_list. If
                                    # season_month_list is None, we obtain a monthly climatology.
                                    # clim is a tuple holding the numpy array of y values to be plotted against
                                    # the sim_times x values, together with the first and last year of the climatology
                                    if clim is None:
                                        print("PolarSeas: no %s data within obs_period %s for %s, not plotted"
                                              % (obs_label, obs_period, sea))
                                        continue
                                    values, first_year, last_year = clim
                                    obs_curves.append((obs_label, '%s (clim %d-%d)' % (obs_label, first_year, last_year),
                                                       sim_times, values))
                                    # We include in the obs_curves list a new tuple with (obs_customname,
                                    # obs_legend, x data to be plotted, y data to be plotted)

                            # model_labels holds every simulation listed in datasets_setup.py and every
                            # observation listed in params_PolarSeas.py
                            # Any of them missing from present_labels has no data here.
                            missing_labels = [m for m in model_labels
                                              if m not in present_labels and m not in obs_labels
                                              and plotted_in_sea(m, sea)]
                            # Observations are left out: a missing observation is just not plotted
                            # if m is in obs_labels, we do not include it in missing_labels even if
                            # there is no data for this observation
                            # A simulation without any point of this sea on its grid is not expected
                            # here: it is not reported as missing either

                            # -- Datasets with at least one value in this season (a simulation without any
                            # -- complete season gives an empty series; an observation without any value
                            # -- within obs_period is already left out of obs_curves)
                            for model_label, time_values, data_values in curves:
                                if len(time_values) > 0:
                                    plotted.add((model_label, variable))
                            for obs_label, legend_label, time_values, data_values in obs_curves:
                                plotted.add((obs_label, variable))

                            fig, ax = plt.subplots(figsize=(6, 4))
                            # New figure created for each sea, each variable and associated diagnostics
                            if not curves and not obs_curves:
                                # -- Always an error message here, regardless of PolarSeas_on_missing_simulations
                                # -- when we don't have any observation nor any model data
                                ax.text(0.5, 0.5, 'No data available for any simulation nor any observation',
                                        ha='center', va='center', wrap=True, transform=ax.transAxes)
                            elif missing_labels and on_missing_simulations == 'error':
                                # -- As soon as a single simulation is missing, a message is shown here
                                # -- instead of the figure with the other simulations and observations
                                ax.text(0.5, 0.5, 'Data missing for: %s' % ', '.join(missing_labels),
                                        ha='center', va='center', wrap=True, transform=ax.transAxes)
                            else:
                                # -- PolarSeas_on_missing_simulations == 'partial' (or nothing missing):
                                # -- plot the simulations that do have data, silently skipping the rest
                                # -- Simulations first, then observations on top, each with a fixed style
                                # -- (same color for a given simulation on every plot, from its rank among
                                # -- the simulations of datasets_setup.py; same style for a given
                                # -- observation on every plot, from its rank in PolarSeas_obs)
                                sim_labels = [m for m in model_labels if m not in obs_labels]
                                # sim_labels : all the simulations in the order of datasets_setup.py,
                                # whether or not they have data on this plot
                                for model_label, time_values, data_values in curves:
                                    color = SIM_COLORS[sim_labels.index(model_label) % len(SIM_COLORS)]
                                    ax.plot(time_values, data_values, lw=1.5, color=color, label=model_label)
                                for obs_label, legend_label, time_values, data_values in obs_curves:
                                    color, linestyle = OBS_STYLES[obs_labels.index(obs_label) % len(OBS_STYLES)]
                                    ax.plot(time_values, data_values, lw=2, color=color, linestyle=linestyle,
                                            label=legend_label, zorder=3)
                                ax.legend(fontsize=8)

                            ax.set_title("%s - %s (%s)" % (sea_name, plot_specs['title'], season_label))
                            ax.set_xlabel('Time')
                            ax.set_ylabel(plot_specs['ylabel'])
                            fig.tight_layout()

                            png_path = os.path.join(workdir, 'ts_%s_%s_%s.png' % (sanitize(sea), variable,
                                                                                   sanitize(season_label)))
                            # one figure per sea, variable and season
                            fig.savefig(png_path, dpi=100)
                            plt.close(fig)

                            row_cells += cell(plot_specs['title'], png_path, thumbnail=thumbN_size, hover=hover,
                                              **alternative_dir)
                        # -- Warnings below the sea title: only those of the datasets plotted in this season
                        sea_warnings = []
                        for model_label, variable, text, is_missing_values in warnings_per_sea.get(sea, []):
                            if (model_label, variable) not in plotted:
                                continue
                            if is_missing_values and (model_label, variable) in dataset_periods:
                                # The missing values are counted by comp_seaiceindex.py over all the months
                                # of the files, not only those of the season shown in this section
                                text += ', i.e. all the months of the %s period of %s' \
                                        % (dataset_periods[(model_label, variable)], model_label)
                                if season_month_list is not None and len(season_month_list) < 12:
                                    # a season shorter than the year (not 'ANM', not 'monthly')
                                    text += ', within and outside %s' % season_label
                            sea_warnings.append(text)
                        if sea_warnings:
                            title += '<br><span style="font-size:70%; color:red">Warning - ' + \
                                     '<br>Warning - '.join(sea_warnings) + '</span>'
                        index += start_line(title) + row_cells
                        index += close_line()
                    index += close_table()


# -----------------------------------------------------------------------------------
# --   End
# -----------------------------------------------------------------------------------
