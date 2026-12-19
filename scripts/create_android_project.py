#!/usr/bin/env python3
"""Scaffold an Android WebView project that loads a decrypted static web game."""

import argparse
import shutil
import sys
from pathlib import Path
from string import Template
from xml.sax.saxutils import escape

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
LANDSCAPE_CSS = SKILL_DIR / "assets" / "android-landscape.css"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

SETTINGS_GRADLE = """pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "$app_name_ascii"
include ':app'
"""

ROOT_BUILD_GRADLE = """plugins {
    id 'com.android.application' version '8.6.1' apply false
}
"""

GRADLE_PROPERTIES = """org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.useAndroidX=true
android.nonTransitiveRClass=true
org.gradle.daemon=false
"""

LOCAL_PROPERTIES = """# Set this to your Android SDK directory.
# Windows example: sdk.dir=D\\:\\\\Android\\\\Sdk
sdk.dir=YOUR_ANDROID_SDK_PATH
"""

WRAPPER_PROPERTIES = """distributionBase=GRADLE_USER_HOME
distributionPath=wrapper/dists
distributionUrl=https\\://services.gradle.org/distributions/gradle-8.9-bin.zip
networkTimeout=10000
validateDistributionUrl=true
zipStoreBase=GRADLE_USER_HOME
zipStorePath=wrapper/dists
"""

APP_BUILD_GRADLE = """plugins {
    id 'com.android.application'
}

android {
    namespace '$package'
    compileSdk $compile_sdk

    defaultConfig {
        applicationId "$package"
        minSdk $min_sdk
        targetSdk $target_sdk
        versionCode 1
        versionName "1.0"
    }

    signingConfigs {
        release {
            storeFile file('debug.keystore')
            storePassword 'android'
            keyAlias 'androiddebugkey'
            keyPassword 'android'
        }
    }

    buildTypes {
        release {
            minifyEnabled false
            signingConfig signingConfigs.release
        }
    }

    compileOptions {
        sourceCompatibility JavaVersion.VERSION_17
        targetCompatibility JavaVersion.VERSION_17
    }
}

dependencies {
}
"""

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application
        android:allowBackup="true"
        android:icon="@mipmap/ic_launcher"
        android:roundIcon="@mipmap/ic_launcher_round"
        android:label="@string/app_name"
        android:theme="@style/AppTheme"
        android:hardwareAccelerated="true"
        android:usesCleartextTraffic="true">
        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:screenOrientation="$orientation"
            android:configChanges="orientation|screenSize|screenLayout|keyboardHidden|uiMode|density|fontScale"
            android:windowSoftInputMode="adjustResize">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""

MAIN_ACTIVITY = """package $package;

import android.app.Activity;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

public class MainActivity extends Activity {
    private WebView web;
    private long lastBack = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        getWindow().setFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN,
                WindowManager.LayoutParams.FLAG_FULLSCREEN);
        View decor = getWindow().getDecorView();
        decor.setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);

        web = new WebView(this);
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setAllowFileAccessFromFileURLs(true);
        s.setAllowUniversalAccessFromFileURLs(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setTextZoom(100);

        web.setWebViewClient(new WebViewClient());
        web.setWebChromeClient(new WebChromeClient());
        web.loadUrl("file:///android_asset/game/index.html");
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            long now = System.currentTimeMillis();
            if (web.canGoBack()) {
                web.goBack();
            } else if (now - lastBack < 2000) {
                finish();
            } else {
                Toast.makeText(this, "再按一次退出", Toast.LENGTH_SHORT).show();
                lastBack = now;
            }
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    protected void onPause() {
        super.onPause();
        web.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION);
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }
}
"""

STRINGS_XML = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">$app_name</string>
</resources>
"""

STYLES_XML = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="AppTheme" parent="android:Theme.Material.Light.NoActionBar.Fullscreen">
        <item name="android:windowNoTitle">true</item>
        <item name="android:windowFullscreen">true</item>
        <item name="android:windowBackground">@android:color/black</item>
    </style>
</resources>
"""


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def largest_png_from_ico(data):
    import struct
    count = struct.unpack_from("<H", data, 4)[0]
    entries = []
    for i in range(count):
        w, h, _c, _r, _p, _b, size, offset = struct.unpack_from("<BBBBHHII", data, 6 + i * 16)
        entries.append((w or 256, h or 256, size, offset))
    entries.sort(key=lambda e: -e[0])
    for _w, _h, size, offset in entries:
        blob = data[offset:offset + size]
        if blob[:8] == PNG_MAGIC:
            return blob
    raise SystemExit("No PNG frame found in ICO")


def install_icon(icon, res_dir):
    data = Path(icon).read_bytes()
    png = data if data[:8] == PNG_MAGIC else largest_png_from_ico(data)
    for density in ("mipmap-mdpi", "mipmap-hdpi", "mipmap-xxhdpi", "mipmap-xxxhdpi"):
        out_dir = res_dir / density
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "ic_launcher.png").write_bytes(png)
    for density in ("mipmap-hdpi", "mipmap-xxhdpi", "mipmap-xxxhdpi"):
        out_dir = res_dir / density
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "ic_launcher_round.png").write_bytes(png)


def patch_index(index_path, landscape):
    if not landscape:
        return
    text = index_path.read_text(encoding="utf-8", errors="ignore")
    import re
    text = re.sub(
        r'<meta\s+name=["\']viewport["\']\s+content=["\'][^"\']*["\']\s*/?>',
        '<meta name="viewport" content="width=1440, user-scalable=no">',
        text,
        count=1,
    )
    if "android-landscape.css" not in text:
        link = '  <link rel="stylesheet" href="styles/android-landscape.css">\n'
        if "</head>" in text:
            text = text.replace("</head>", link + "</head>", 1)
        else:
            text += link
    index_path.write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-dir", required=True, help="Decrypted static web root containing index.html")
    parser.add_argument("--out-dir", required=True, help="Android project root to create")
    parser.add_argument("--package", default="com.example.webgame")
    parser.add_argument("--app-name", default="WebGame")
    parser.add_argument("--icon", help="Source .ico or .png for launcher icon")
    parser.add_argument("--orientation", choices=("landscape", "portrait"), default="landscape")
    parser.add_argument("--min-sdk", type=int, default=24)
    parser.add_argument("--target-sdk", type=int, default=34)
    parser.add_argument("--compile-sdk", type=int, default=34)
    parser.add_argument("--landscape", action="store_true", help="Apply 1440px viewport and side-by-side CSS")
    parser.add_argument("--force", action="store_true", help="Allow writing into a non-empty directory")
    args = parser.parse_args()

    web = Path(args.web_dir).resolve()
    out = Path(args.out_dir).resolve()
    if not (web / "index.html").exists():
        raise SystemExit("web-dir must contain index.html")
    if out.exists() and any(out.iterdir()) and not args.force:
        raise SystemExit("out-dir is not empty; pass --force to overwrite")

    values = {
        "app_name": escape(args.app_name),
        "app_name_ascii": "".join(c if c.isalnum() else "_" for c in args.app_name) or "WebGame",
        "package": args.package,
        "min_sdk": args.min_sdk,
        "target_sdk": args.target_sdk,
        "compile_sdk": args.compile_sdk,
        "orientation": args.orientation,
    }

    write(out / "settings.gradle", Template(SETTINGS_GRADLE).substitute(values))
    write(out / "build.gradle", Template(ROOT_BUILD_GRADLE).substitute(values))
    write(out / "gradle.properties", GRADLE_PROPERTIES)
    write(out / "local.properties", LOCAL_PROPERTIES)
    write(out / "gradle/wrapper/gradle-wrapper.properties", WRAPPER_PROPERTIES)
    write(out / "app/build.gradle", Template(APP_BUILD_GRADLE).substitute(values))
    write(out / "app/src/main/AndroidManifest.xml", Template(MANIFEST).substitute(values))
    write(out / f"app/src/main/java/{args.package.replace('.', '/')}/MainActivity.java",
          Template(MAIN_ACTIVITY).substitute(values))
    write(out / "app/src/main/res/values/strings.xml", Template(STRINGS_XML).substitute(values))
    write(out / "app/src/main/res/values/styles.xml", STYLES_XML)

    assets_game = out / "app/src/main/assets/game"
    assets_game.mkdir(parents=True, exist_ok=True)
    shutil.copytree(web, assets_game, dirs_exist_ok=True)

    if args.landscape:
        styles_dir = assets_game / "styles"
        styles_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(LANDSCAPE_CSS, styles_dir / "android-landscape.css")
        patch_index(assets_game / "index.html", True)

    if args.icon:
        install_icon(args.icon, out / "app/src/main/res")

    print("Android project created:", out)
    print("Assets copied:", assets_game)
    if not (out / "app/debug.keystore").exists():
        print("\nCreate signing key first:")
        print("keytool -genkeypair -v -keystore app/debug.keystore -alias androiddebugkey "
              "-storepass android -keypass android -keyalg RSA -keysize 2048 -validity 10000 "
              '-dname "CN=Android Debug,O=Android,C=US"')
    print("\nNext: set sdk.dir in local.properties, then run: gradle assembleRelease")


if __name__ == "__main__":
    main()
