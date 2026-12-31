package com.beyondx.romsettings;

import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Button;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

import dev.oneuiproject.oneui.layout.ToolbarLayout;

public class AboutReBeyondActivity extends AppCompatActivity {

    private static final String ROM_BETA_NUM = "3";
    private static final String ROM_PORT_NUM = "103";

    private static final String URL_REPO_GITHUB   = "https://github.com/dlawoals2713/ReBeyond-9.5";
    private static final String URL_GPLV3         = "https://www.gnu.org/licenses/gpl-3.0.html";
    private static final String URL_ONEUI_DESIGN  = "https://github.com/tribalfs/oneui-design";
    private static final String URL_ARTISAN       = "https://github.com/Android-Artisan";
    private static final String URL_CREEEEGER     = "https://github.com/Creeeeger/9820_kernel";
    private static final String URL_EXTREMEROM    = "https://github.com/ExtremeXT";
    private static final String URL_UN1CA         = "https://github.com/salvogiangri/UN1CA";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_about_rebeyond);

        ToolbarLayout toolbarLayout = findViewById(R.id.about_toolbar_layout);
        toolbarLayout.setTitle(getString(R.string.title_about_rebeyond));
        toolbarLayout.setShowNavigationButtonAsBack(true);

        TextView versionText = findViewById(R.id.about_version_text);
        versionText.setText(getString(R.string.footer_version, ROM_BETA_NUM, ROM_PORT_NUM));

        TextView deviceKernelText = findViewById(R.id.about_device_kernel_text);
        deviceKernelText.setText(R.string.about_device_kernel);

        bindLink(R.id.card_license, URL_GPLV3);
        bindLink(R.id.card_oneui_design, URL_ONEUI_DESIGN);
        bindLink(R.id.card_credit_artisan, URL_ARTISAN);
        bindLink(R.id.card_credit_creeeeger, URL_CREEEEGER);
        bindLink(R.id.card_credit_extreme, URL_EXTREMEROM);
        bindLink(R.id.card_credit_un1ca, URL_UN1CA);

        Button githubBtn = findViewById(R.id.btn_about_github);
        githubBtn.setOnClickListener(v -> openUrl(URL_REPO_GITHUB));
    }

    private void bindLink(int viewId, String url) {
        findViewById(viewId).setOnClickListener(v -> openUrl(url));
    }

    private void openUrl(String url) {
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
            startActivity(intent);
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, R.string.toast_no_browser, Toast.LENGTH_SHORT).show();
        }
    }
}
