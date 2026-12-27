"""Concrete Paver: four ranges (0.15, 0.5, 1.0 m/s and 20 km/h travel), and grade following's cross slope worked out over the
pan's full width: Grade:cross_error() is the +x end's height over the whole 7.3 m edge, as 30 logged readings showed.
Runs after paver_finish.py. usage: paver_ranges.py <mod folder>..."""
import sys
from paver_finish import F

def toml(d):
    f = F(d + '/concrete_paver.toml'); o = f.one
    o('range_rpm = [1600, 1900, 2100]', 'range_rpm = [1600, 1900, 2100, 2100]')
    o('positions = [0.027, 0.091, 1.0]\n', 'positions = [0.027, 0.091, 0.179, 1.0]\n')
    o('start = 1                  # v16: start in range 2 (travel, ~0.5 m/s); range 1 is the paving creep, 3 full speed',
      'start = 1                  # range 2. Ranges: 1 = 0.15 m/s, 2 = 0.5 m/s, 3 = 1.0 m/s (all pave), 4 = 20 km/h travel')
    f.save()

def step(d):
    f = F(d + '/concrete_paver_step.luau'); o = f.one
    o('kit.hold:cross_error() / 3.65,', 'kit.hold:cross_error() / 7.3,')
    o('a stopped engine, range 3 with Pave on', 'a stopped engine, range 4 with Pave on')
    o('if share < 0.05 then 1 elseif share < 0.5 then 2 else 3', 'if share < 0.05 then 1 elseif share < 0.13 then 2 elseif share < 0.5 then 3 else 4')
    o('laying and range == 3 then stop = "range 3 is too fast to pave"', 'laying and range == 4 then stop = "range 4 is too fast to pave"')
    f.save()

if __name__ == '__main__':
    for d in sys.argv[1:]: toml(d); step(d)
