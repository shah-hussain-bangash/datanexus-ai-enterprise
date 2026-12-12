import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { DEFAULT_TAXI_MONTH, isTaxiMonth, TAXI_REPORTING_MONTHS, taxiAssistantHref, taxiMonthName } from "../taxi-reporting-months";
import Assistant from "./assistant";
import styles from "./assistant.module.css";

export const metadata: Metadata = { title: "Taxi Metrics Assistant | DataNexus" };

export default function MetricsAssistantPage({ searchParams }: { searchParams: { month?: string | string[] } }) {
  const signedIn = Boolean(cookies().get("datanexus_session")?.value);
  const requestedMonth = searchParams.month ?? DEFAULT_TAXI_MONTH;
  const month = typeof requestedMonth === "string" && isTaxiMonth(requestedMonth) ? requestedMonth : null;
  const period = month ? taxiMonthName(month, true) : null;

  return (
    <main className={styles.page}>
      <div className={styles.frame}>
        <nav className={styles.nav} aria-label="Breadcrumb">
          <Link href={{
            pathname: "/workspaces",
            query: { domain: "mobility", view: "historical", ...(month && { month }) },
            hash: "taxi-gold-reporting",
          }}>Urban Mobility</Link>
          <span aria-hidden="true">/</span>
          <span aria-current="page">Taxi Metrics Assistant</span>
        </nav>
        <header className={styles.hero}>
          <div>
            <p className={styles.source}>NYC TLC · Yellow Taxi</p>
            <h1>Taxi Metrics Assistant</h1>
            <p>{period ? `Ask about the ${period} report. Each answer cites the snapshot and fields used.`
              : "Choose a reporting month to ask a taxi question."}</p>
          </div>
        </header>
        <nav className={styles.months} aria-label="Taxi assistant reporting month">
          {TAXI_REPORTING_MONTHS.map(option => (
            <Link key={option} href={taxiAssistantHref(option)} aria-current={month === option ? "page" : undefined}>
              {taxiMonthName(option, true)}
            </Link>
          ))}
        </nav>
        {signedIn ? (
          month && period && <Assistant key={month} month={month} period={period} />
        ) : (
          <section className={styles.card} aria-labelledby="sign-in-title">
            <h2 id="sign-in-title">Sign in to ask a question</h2>
            <p>The assistant uses your existing DataNexus portal session.</p>
            <Link className={styles.primary} href="/sign-in">Sign in</Link>
          </section>
        )}
      </div>
    </main>
  );
}
