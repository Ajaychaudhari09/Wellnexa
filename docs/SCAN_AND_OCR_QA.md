# Barcode lookup and OCR review

## Packaged food
1. Sign in as a patient and open **Nutrition → Scan barcode**.
2. Photograph the code or enter its printed digits. The browser decodes the picture locally; the backend sends only validated digits to [Open Food Facts](https://openfoodfacts.github.io/documentation/docs/Product-Opener/v2/products/get-product-by-code/).
3. Compare the product, nutrition panel and allergens with the physical package. A blank catalog field is unknown, not zero or allergen-free. The per-100 basis is confirmed from the physical label before portion math.
4. Pick grams or milliliters, enter the amount, date and meal, then confirm. A lookup does not save anything. Incomplete core nutrition, unknown codes and unavailable catalog responses do not produce a log entry. The regular catalog log stays available.
5. Open **Nutrients for this portion** in the saved food log. Confirm the available label values and their units, including sodium in milligrams. A missing field remains “Not listed.”
6. Verify that Nutrition and the dashboard show the entry after reload. Retrying the same confirmation cannot add a duplicate; scan again to log a new portion. No migration is required: it is saved as the existing patient-owned food entry kind.

This is a packaged barcode lookup, not an AI estimate from a photo of the meal. It is not a medicine lookup. Product data is attributed to Open Food Facts (ODbL); it may differ from the physical package.

## OCR
Upload synthetic report and prescription examples separately. Check queued/processing/review, compare the candidate with the extracted source page and the original, and confirm only the right type. A lab report cannot create a prescription; a prescription cannot create a lab result. Test a mismatched multi-item confirmation to ensure it saves nothing.

## Release checks
- Test on a real Android and iPhone with a local barcode and a missing barcode before public rollout. The camera/file picker is platform-dependent; typed digits remain available.
- Verify that Render can reach the catalog, then test saving and reload through both deployed frontend and backend.
- Keep the transactional-email rollout separate. Confirm the Gmail redeploy and actual inbox receipt before marking live signup verification fixed.
- Do not run a production database migration or use real patient records to validate this patch.
