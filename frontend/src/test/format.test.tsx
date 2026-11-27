import { render } from "@testing-library/react";
import { WithPlaceholders } from "../components/ui";
import { cos, sd, shortTitle, zoneName } from "../lib/format";

describe("format helpers", () => {
  it("shows cosine as a decimal, never a percentage", () => {
    expect(cos(0.5234)).toBe("0.52");
    expect(cos(null)).toBe("–");
  });
  it("formats SD with sign", () => {
    expect(sd(7.384)).toBe("+7.38 SD");
    expect(sd(-1.2)).toBe("−1.20 SD");
  });
  it("shortens O*NET qualifiers", () => {
    expect(shortTitle("Computer Programmers, Except Web")).toBe("Computer Programmers");
    expect(zoneName("Job Zone Four: Considerable Preparation Needed")).toBe("Considerable preparation needed");
  });
});

describe("placeholders", () => {
  it("highlights a nested placeholder as one mark", () => {
    const { container } = render(<WithPlaceholders text="Built APIs [add a result, e.g. [X%] faster, only if accurate]" />);
    const marks = container.querySelectorAll("mark");
    expect(marks).toHaveLength(1);
    expect(marks[0].textContent).toContain("[X%] faster");
  });
});
