/**
 * AgroSentinel Client Script (Skeleton)
 * 
 * Captures form inputs, sends a POST request to the FastAPI diagnose endpoint,
 * and writes the raw JSON result directly to the results container placeholder.
 * Dynamic layout rendering will be built once the API output schema is finalized.
 */

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("diagnose-form");
    const fileInput = document.getElementById("file-input");
    const latInput = document.getElementById("latitude");
    const lonInput = document.getElementById("longitude");
    const farmerIdInput = document.getElementById("farmer-id");
    const resultsContent = document.getElementById("results-content");

    form.addEventListener("submit", async (e) => {
        e.preventDefault();

        resultsContent.textContent = "Processing crop diagnosis...";

        const formData = new FormData();
        formData.append("image", fileInput.files[0]);
        formData.append("latitude", latInput.value);
        formData.append("longitude", lonInput.value);
        formData.append("farmer_id", farmerIdInput.value);

        try {
            const response = await fetch("http://127.0.0.1:8080/api/diagnose", {
                method: "POST",
                body: formData
            });

            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }

            const json = await response.json();
            
            // Print raw JSON response directly in the placeholder
            resultsContent.innerHTML = `<pre>${JSON.stringify(json, null, 2)}</pre>`;
            
        } catch (error) {
            console.error("Diagnosis error:", error);
            resultsContent.textContent = `Error: ${error.message}`;
        }
    });
});
