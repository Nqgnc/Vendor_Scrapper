"""Use four searchable fixture queries; keep real dispatcher, subprocesses and merge."""
import run
fixture=['Q1','Q2','Q3','Q4']
if hasattr(run,'load_maps_scraper_module'):
    original=run.load_maps_scraper_module
    def load(name):
        module=original(name)
        module.build_full_query_list=lambda:fixture.copy()
        return module
    run.load_maps_scraper_module=load
else:
    run.build_full_query_list=lambda:fixture.copy()
run.main()
