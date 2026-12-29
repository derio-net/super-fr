# Interactive batch workers in verified Herdr tabs

One phase: #2290 is one ask in one runner. The spec has the measured window behaviour and the rules.

Order: the window seam and rules first, against captured answers; then the runner; then the driver and `batch replace`; then the scenarios, the live walk and the pages.

Two limits hold for every step. The operator's hc core, Herdr window and live workers are never touched: real hc and `herdr-app` calls go only to a disposable `HC_SESSION` and `HERDR_APP_HOME`. Showing a worker can never fail a dispatch or remove a terminal.
