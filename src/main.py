from __future__ import annotations

import sys
from datetime import datetime

from .config import get_paths
from .registry_loader import load_company_sources_from_excel
from .storage import Storage
from .utils.logging import setup_logger


def main() -> int:
    paths = get_paths()
    logger = setup_logger(paths.logs_dir)

    storage = Storage(paths.db_path)
    storage.init_db()

    run_id = storage.start_run()
    logger.info(f"Run started: run_id={run_id}")

    try:
        # Load company registry
        sources = load_company_sources_from_excel(paths.sources_excel)
        logger.info(f"Loaded {len(sources)} companies from registry: {paths.sources_excel}")

        # Upsert into DB
        storage.upsert_companies(sources)
        logger.info("Upserted companies into SQLite")

        # List active companies
        active_rows = storage.get_active_companies()
        logger.info(f"Active companies: {len(active_rows)}")

                # Scrape + store (Phase 1: generic only)
        from .models import CompanySource
        from .scrape.adapters.generic_html import GenericHtmlScraper
        from .utils.logging import log_scrape_failure
        from .scrape.adapters.generic_html import GenericHtmlScraper
        from .scrape.adapters.stripe import StripeJobsScraper

        generic_scraper = GenericHtmlScraper()
        stripe_scraper = StripeJobsScraper()


        inserted_total = 0
        updated_total = 0

        for r in active_rows:
            company = CompanySource(
                company_name=r["company_name"],
                career_url=r["career_url"],
                industries=[x.strip() for x in (r["industries"] or "").split(",") if x.strip()],
                markets=[x.strip() for x in (r["markets"] or "").split(",") if x.strip()],
                ats_type=r["ats_type"],
                active=bool(r["active"]),
                notes=r["notes"],
            )

            if company.ats_type not in {"generic", "unknown", "stripe"}:
                logger.info(f"Skipping company (ats_type not supported yet): {company.company_name} ats_type={company.ats_type}")
                continue


            if company.ats_type == "stripe":
                result = stripe_scraper.scrape(company)
            else:
                # fallback for generic/unknown
                result = generic_scraper.scrape(company)


            if not result.success:
                log_scrape_failure(paths.logs_dir, company.company_name, company.career_url, result.error_message or "unknown error")
                logger.info(f"Scrape failed: {company.company_name}")
                continue

            ins, upd = storage.upsert_jobs_for_company(company, result.jobs)
            inserted_total += ins
            updated_total += upd
            logger.info(f"Scraped {company.company_name}: jobs={len(result.jobs)} inserted={ins} updated={upd}")

        logger.info(f"Scrape summary: inserted_total={inserted_total} updated_total={updated_total}")

                # Rank + export (Phase 1)
        from .matching.profile_loader import load_role_profiles
        from .matching.ranker import RoleRanker
        from .outputs.exporters import export_ranked_jobs_csv

        roles = load_role_profiles(paths.role_profiles_dir)
        logger.info(f"Loaded role profiles: {len(roles)}")

        active_rows = storage.get_active_jobs()
        active_jobs = [storage.row_to_jobposting(r) for r in active_rows]
        logger.info(f"Candidate active jobs for ranking: {len(active_jobs)} (all active jobs)")


        ranker = RoleRanker()

        for role in roles:
            ranked = ranker.rank(role, active_jobs)
            logger.info(f"Role '{role.role_name}': matched_jobs={len(ranked)}")

            paths_out = export_ranked_jobs_csv(
                outputs_dir=paths.outputs_dir,
                role_name=role.role_name,
                ranked=ranked,
                top_n=20,
            )
            logger.info(f"Wrote outputs for '{role.role_name}': top={paths_out['top_csv']} all={paths_out['all_csv']}")

        # For now: just prove the pipeline works end-to-end.
        storage.finish_run(run_id, status="success")
        logger.info(f"Run finished: run_id={run_id} status=success")

        return 0

    except Exception as e:
        storage.finish_run(run_id, status="failed", notes=str(e))
        logger.exception(f"Run failed: run_id={run_id} error={e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
