package saki;

import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** A dependency-free bench engine. The desktop supplies units as separate arguments.
 * A result contains either a calculation or the exact input field requiring attention.
 */
public final class BenchCalculation {
    private static final List<String> FIELDS = List.of("c1", "v1", "c2", "v2");
    private static final Map<String, Double> VOLUME = Map.of("µL", 1d, "mL", 1000d, "L", 1e6);
    private static final Map<String, Double> MASS = Map.of("µg/mL", 1d, "mg/mL", 1000d, "ng/mL", .001d);
    private static final Map<String, Double> MOLAR = Map.of("µM", 1d, "mM", 1000d);
    private static String input(String key, String message) { return "INPUT\t" + key + "\t" + message; }
    private static String number(double value) { return String.format(Locale.ROOT, "%.7g", value); }

    static String solve(Map<String, String> form) {
        Map<String, Double> values = new HashMap<>();
        Map<String, Double> scales = new HashMap<>();
        String missing = null;
        for (String key : FIELDS) {
            String unit = form.getOrDefault(key + "u", key.startsWith("v") ? "µL" : "µg/mL");
            Map<String, Double> units = key.startsWith("v") ? VOLUME : (MOLAR.containsKey(unit) ? MOLAR : MASS);
            if (!units.containsKey(unit)) return input(key + "u", "Select a supported unit.");
            scales.put(key, units.get(unit));
            String raw = form.getOrDefault(key, "").trim();
            if (raw.isEmpty()) {
                if (missing != null) return input(missing, "Supply another known value. Leave one variable blank.");
                missing = key;
            } else {
                try {
                    double normalized = Double.parseDouble(raw) * units.get(unit);
                    if (!Double.isFinite(normalized) || normalized <= 0) return input(key, "Enter a positive finite value.");
                    values.put(key, normalized);
                } catch (NumberFormatException e) { return input(key, "Enter a number."); }
            }
        }
        if (MOLAR.containsKey(form.get("c1u") == null ? "" : form.get("c1u")) !=
            MOLAR.containsKey(form.get("c2u") == null ? "" : form.get("c2u")))
            return input("c2u", "Use compatible concentration dimensions.");
        // Convert first so that a millilitre and a microlitre cannot silently cancel.
        if (missing != null) {
            String partner = Map.of("c1","v1","v1","c1","c2","v2","v2","c2").get(missing);
            boolean left = missing.endsWith("1");
            double solved = values.get(left ? "c2" : "c1") * values.get(left ? "v2" : "v1") / values.get(partner);
            if (!Double.isFinite(solved) || solved <= 0) return input(missing, "Result falls outside the supported numeric range.");
            values.put(missing, solved);
        }
        double a = values.get("c1") * values.get("v1"), b = values.get("c2") * values.get("v2");
        if (!Double.isFinite(a) || !Double.isFinite(b) || Math.abs(a-b) > Math.max(a,b)*1e-7)
            return input("v2", "The two sides of C₁V₁ = C₂V₂ disagree.");
        double diluent = values.get("v2") - values.get("v1");
        if (diluent < -1e-9) return input("v1", "Stock volume exceeds final volume.");
        String result = missing == null ? "All four values balance." :
            missing.toUpperCase(Locale.ROOT) + " = " + number(values.get(missing)/scales.get(missing)) + " " +
            form.getOrDefault(missing + "u", missing.startsWith("v") ? "µL" : "µg/mL");
        return "OK\t\t" + result + " · diluent " + number(Math.max(0,diluent)) + " µL";
    }
    public static void main(String[] args) {
        Map<String,String> form = new HashMap<>();
        for (int i = 0; i + 1 < args.length; i += 2) form.put(args[i], args[i+1]);
        System.out.println(solve(form));
    }
}
