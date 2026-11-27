import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { formatRange, lakhs, resetSalaryCache, type Salary } from "../lib/salary";
import { SalaryRange } from "../workspace/SalaryRange";

const base = { title: "Data Analyst", location: "Pune, India", currency: "INR", period: "year", source: { name: "Adzuna", label: "Salary data from the Adzuna API", url: "https://www.adzuna.in" } } as const;

function serve(body: Partial<Salary>) {
  const fetchMock = vi.fn(async (_url: RequestInfo | URL) => new Response(JSON.stringify({ ...base, ...body }), { status: 200, headers: { "Content-Type": "application/json" } }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("salary formatting", () => {
  it("shows lakhs per annum", () => {
    expect(lakhs(525_000)).toBe("5.3");
    expect(lakhs(600_000)).toBe("6");
    expect(lakhs(1_450_000)).toBe("15");
    expect(formatRange(525_000, 775_000)).toBe("₹5.3–7.8 LPA");
    expect(formatRange(600_000, 600_000)).toBe("₹6 LPA");
  });
});

describe("SalaryRange", () => {
  beforeEach(() => resetSalaryCache());
  afterEach(() => vi.unstubAllGlobals());

  it("shows the range, median, ad count and Adzuna credit", async () => {
    const f = serve({ status: "ok", low: 525_000, median: 650_000, high: 775_000, sample_size: 12 });
    render(<SalaryRange title="Data Analyst" city="Pune" />);
    expect(await screen.findByText("₹5.3–7.8 LPA")).toBeInTheDocument();
    expect(screen.getByText(/Median ₹6.5 LPA · 12 ads with posted pay/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Adzuna" })).toHaveAttribute("href", "https://www.adzuna.in");
    expect(String(f.mock.calls[0][0])).toBe("/api/salary?title=Data+Analyst&city=Pune");
  });

  it("says so when there are too few ads, and shows no number", async () => {
    serve({ status: "no_data" });
    render(<SalaryRange title="Astronomer" city="Pune" />);
    expect(await screen.findByText(/Not enough ads with posted pay/)).toBeInTheDocument();
    expect(screen.queryByText(/LPA/)).toBeNull();
  });

  it("renders nothing when no Adzuna key is set", async () => {
    const f = serve({ status: "not_configured" });
    const { container } = render(<SalaryRange title="Data Analyst" city="" />);
    await vi.waitFor(() => expect(f).toHaveBeenCalled());
    await vi.waitFor(() => expect(container).toBeEmptyDOMElement());
  });

  it("asks the server once per title and city", async () => {
    const f = serve({ status: "ok", low: 500_000, median: 600_000, high: 700_000, sample_size: 6 });
    render(
      <>
        <SalaryRange title="Data Analyst" city="Pune" />
        <SalaryRange title="data analyst" city="pune" />
      </>,
    );
    expect(await screen.findAllByText("₹5–7 LPA")).toHaveLength(2);
    expect(f).toHaveBeenCalledTimes(1);
  });
});
