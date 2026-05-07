import streamlit as st
import subprocess
import os

st.set_page_config(page_title="GST Reconciliation")

st.title("GST GSTR-2B Reconciliation")

st.write("Upload Purchase Register and GSTR2B files")

# Upload Purchase Register
pr_file = st.file_uploader(
    "Upload Purchase Register",
    type=["xlsx", "xls", "csv"]
)

# Upload GSTR2B
gstr2b_file = st.file_uploader(
    "Upload GSTR2B",
    type=["xlsx", "xls", "csv"]
)

# Run Button
if st.button("Run Reconciliation"):

    if pr_file and gstr2b_file:

        try:

            # Save uploaded files
            with open(pr_file.name, "wb") as f:
                f.write(pr_file.getbuffer())

            with open(gstr2b_file.name, "wb") as f:
                f.write(gstr2b_file.getbuffer())

            # Output filename
            output_file = "reconciliation_output.xlsx"

            # Command
            command = [
                "py",
                "gst_reconciliation.py",
                pr_file.name,
                gstr2b_file.name,
                "-o",
                output_file
            ]

            # Run reconciliation
            result = subprocess.run(
                command,
                capture_output=True,
                text=True
            )

            # Show logs
            st.text(result.stdout)

            if result.stderr:
                st.error(result.stderr)

            # Check output exists
            if os.path.exists(output_file):

                st.success("Reconciliation Completed")

                with open(output_file, "rb") as file:

                    st.download_button(
                        label="Download Reconciliation File",
                        data=file,
                        file_name=output_file,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )

            else:

                st.error("Output file not generated")

        except Exception as e:

            st.error(str(e))

    else:

        st.error("Please upload both files")