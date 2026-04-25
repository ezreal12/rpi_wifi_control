# RPi5(Debian Bookworm aarch64)에서 Android APK 빌드 — 완전 가이드

본 문서는 **Raspberry Pi 5 (8GB, Debian Bookworm aarch64)** 환경에서 본 프로젝트의
Android 앱(`android_app/`)을 처음부터 빌드하기 위한 모든 절차와, 실제로 부딪힌
모든 함정/해결책/참고 URL을 정리한다. 이 문서만 보고도 **다른 RPi 장비에서**
동일한 빌드가 가능해야 한다.

대상 디바이스 검증: **Galaxy S25 Ultra (SM-S938N, Android 16)**.

---

## 0. TL;DR (재현 절차)

```bash
# 0-1) JDK 21 + 빌드 도구
sudo apt-get update
sudo apt-get install -y openjdk-21-jdk-headless adb fastboot \
    build-essential autoconf automake libtool pkg-config \
    patchelf python3-pip python3-setuptools \
    devscripts dpkg-dev fakeroot debhelper

# 0-2) Android SDK (command-line-tools만 받아 sdkmanager로 설치)
mkdir -p ~/Android/Sdk/cmdline-tools
cd /tmp && wget https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip
unzip -q commandlinetools-linux-*.zip -d ~/Android/Sdk/cmdline-tools
mv ~/Android/Sdk/cmdline-tools/cmdline-tools ~/Android/Sdk/cmdline-tools/latest
export ANDROID_HOME=~/Android/Sdk
export PATH=$PATH:$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools
yes | sdkmanager --licenses
sdkmanager "platform-tools" "build-tools;35.0.0" "platforms;android-34"

# 0-3) Gradle 8.10.2 (gradlew 사용을 위해 최초 1회 wrapper 생성)
wget https://services.gradle.org/distributions/gradle-8.10.2-bin.zip -P /tmp
sudo unzip -q /tmp/gradle-8.10.2-bin.zip -d /opt
export PATH=$PATH:/opt/gradle-8.10.2/bin

# 0-4) aapt2 ARM64 native 빌드 (§3 참조)
#      → /home/$USER/Android/Sdk/build-tools/35.0.0/aapt2 가 ARM64 ELF가 되도록 교체

# 0-5) ADB native 교체 (§7 참조)
sudo apt-get install -y adb            # /usr/bin/adb 가 ARM64 native
mv $ANDROID_HOME/platform-tools/adb $ANDROID_HOME/platform-tools/adb.x86-64.bak
ln -s /usr/bin/adb $ANDROID_HOME/platform-tools/adb

# 0-6) 빌드
cd android_app
./gradlew assembleDebug --no-daemon --stacktrace
# → app/build/outputs/apk/debug/app-debug.apk
```

본 가이드의 §1–§9 모든 단계를 실제로 수행하지 않으면 위 한 줄짜리는 **반드시
중간에 실패한다**. 아래에서 단계별 근거와 우회한 함정을 정리한다.

---

## 1. 왜 RPi에서 빌드하는가 / 이 문서의 가정

- 본 프로젝트는 RPi가 GUI 없이 헤드리스로 동작하면서 동시에 개발 환경이기도
  하다. 빠른 반복을 위해 동일 디바이스에서 빌드/디플로이를 수행한다.
- **RPi 5 / 4 (aarch64) Debian Bookworm**을 가정한다.
- **`sudo` 권한이 필요하다** (apt 설치, /opt 쓰기, polkit 등).
- 인터넷 연결 필수 (Maven Central, Google Maven, Debian source).

### 본 환경에서 검증한 버전 매트릭스

| 항목 | 버전 | 비고 |
|------|------|------|
| OS | Debian Bookworm aarch64 (kernel 6.12.75+rpt-rpi-2712) | RPi5 |
| RAM | 8 GB | `-Xmx1536m`로 제한 (§5) |
| JDK | OpenJDK 21 (`openjdk-21-jdk-headless`) | system-wide |
| Gradle | 8.10.2 | `gradle-wrapper`로 고정 |
| AGP | 8.7.x (Compose BOM 2024.09.03 호환) | |
| Kotlin | 2.0.21 | |
| compileSdk / targetSdk | **34** | (35 시도 시 ARSC 호환성 실패 — §4) |
| build-tools | 35.0.0 | 그러나 그 안의 aapt2는 직접 빌드한 14 버전 |
| aapt2 | **2.19-debian** (직접 빌드) | (Maven에 올라온 aapt2-8.7.0은 x86-64 only) |
| adb | 1.0.41, **34.0.5-debian** (Debian apt 패키지) | (SDK platform-tools adb는 x86-64 only) |

---

## 2. 빌드 도구 체인 — Gradle / SDK / JDK

### 2-1. JDK 21 시스템 설치 (`auto-download=false`)

Gradle은 기본적으로 toolchain을 자동 다운로드하지만, RPi에서는 인터넷 대역폭과
디스크가 비싸므로 시스템 JDK를 못박는다.

`android_app/gradle.properties`:

```properties
org.gradle.java.installations.auto-download=false
org.gradle.java.installations.paths=/usr/lib/jvm/java-21-openjdk-arm64
```

> **함정**: AGP 8.x는 JDK 17+를 요구한다. JDK 11이 깔려 있으면 다음과 같이 실패한다:
> `Toolchain installation '...' does not provide JAVA_COMPILER`
> 해결: `sudo apt install openjdk-21-jdk-headless`

### 2-2. Gradle Wrapper

처음 한 번만 wrapper를 생성한다. 이후로는 `./gradlew`만 쓰면 된다.

```bash
gradle wrapper --gradle-version 8.10.2 --distribution-type bin
```

### 2-3. Android SDK 구성

```bash
sdkmanager "platform-tools" "build-tools;35.0.0" "platforms;android-34"
```

`platforms;android-35`도 같이 깔아도 무해하지만, **본 프로젝트는 compileSdk
34로 빌드**한다. 이유는 §4.

`android_app/local.properties`:

```properties
sdk.dir=/home/siusiu/Android/Sdk
```

`local.properties`는 **각 머신마다 다르므로 절대 커밋하지 않는다** (`.gitignore`).

---

## 3. aapt2 ARM64 native 빌드 — 본 작업의 가장 큰 함정

### 3-1. 무엇이 문제인가

Android Gradle Plugin은 빌드 중 **`aapt2`** (Android Asset Packaging Tool 2)를
호출하여 리소스(`res/`)를 컴파일하고 APK에 묶는다. 그런데 Google이 Maven
Central(또는 Google Maven)에 publish하는 `aapt2-X.Y.Z-linux.jar`는
**x86-64 ELF만 포함**한다.

확인:
```bash
file ~/.gradle/caches/modules-2/files-2.1/com.android.tools.build/aapt2/8.7.0-12006047/.../aapt2-8.7.0-12006047-linux/aapt2
# → ELF 64-bit LSB executable, x86-64
```

→ RPi5(aarch64)에서 그대로 실행하면:
```
Failed to start AAPT2 process.
Cannot run program "...aapt2": error=8, Exec format error
```

### 3-2. 실패한 우회 시도들 (남기는 이유: 다른 사람 헛수고 방지)

#### ❌ 시도 A — qemu-user-static
```bash
sudo apt install qemu-user-static binfmt-support
```
binfmt가 x86-64 ELF를 잡지만 Debian Bookworm aarch64 호스트에 `/lib64/ld-linux-x86-64.so.2`(amd64 동적 링커)가 없어 즉시 실패:
```
qemu-x86_64: Could not open '/lib64/ld-linux-x86-64.so.2': No such file or directory
```
- 참고: <https://wiki.debian.org/QemuUserEmulation>

#### ❌ 시도 B — amd64 multi-arch
```bash
sudo dpkg --add-architecture amd64
sudo apt update
sudo apt install libc6:amd64
```
RPi의 `libc6:arm64`와 충돌하여 의존성이 풀리지 않음 (Bookworm은
multi-arch foreign 잘 안 풀리는 케이스가 많음).
- 참고: <https://wiki.debian.org/Multiarch/HOWTO>

#### ❌ 시도 C — `lzhiyong/aapt2-static` (GitHub)
- URL: <https://github.com/lzhiyong/aapt2-static>
- aarch64 정적 바이너리 제공. 그러나 **Android Bionic libc** 기반이라 호스트
  Debian glibc에서 실행하면 즉시 SEGV:
```
execve(...) = -1 EINVAL
+++ killed by SIGSEGV +++
```

#### ❌ 시도 D — Arch Linux ARM 패키지 차용
- 검색 결과 `aapt2`는 Arch Linux ARM 공식/AUR에 **없다** (Android Studio Arch
  package에도 통째로 들어있지 않음).

#### ✅ 시도 E (성공) — **Debian source 패키지 직접 빌드**

Debian이 `android-platform-frameworks-base` 소스 패키지를 유지보수하고 있다.
여기에는 ARM64에서 컴파일 가능한 aapt2가 포함된다.

```bash
# 의존성
sudo apt-get install -y devscripts dpkg-dev fakeroot debhelper \
    libprotobuf-dev protobuf-compiler libpng-dev zlib1g-dev \
    liblz4-dev libexpat1-dev libfmt-dev libpcre2-dev \
    libstdc++-12-dev cmake ninja-build patchelf

# 1) deb-src 활성화
sudo sed -i 's/^# deb-src/deb-src/' /etc/apt/sources.list /etc/apt/sources.list.d/*.list 2>/dev/null
sudo apt-get update

# 2) 소스 받기
mkdir -p ~/build-env/aapt2-source && cd ~/build-env/aapt2-source
apt-get source android-platform-frameworks-base
cd android-platform-frameworks-base-14~beta1

# 3) 빌드 (build-arch 타겟만)
sudo apt-get build-dep ./
dpkg-buildpackage --target=build-arch -us -uc -nc -b 2>&1 | tee build.log

# 4) 결과: debian/out/aapt2 (ARM64 native, 동적 링킹)
file debian/out/aapt2
# → ELF 64-bit LSB pie executable, ARM aarch64, dynamically linked
```

> 패키지 이름은 Debian 버전에 따라 다를 수 있다. Bookworm: `14~beta1-3`. 항상
> `apt-cache search android-platform-frameworks-base`로 확인.

### 3-3. RPATH 패치 — `libbase.so.0` not found

Debian이 빌드한 aapt2는 `/usr/lib/aarch64-linux-gnu/android/libbase.so.0`,
`libandroidfw.so.0`에 의존하지만 평소엔 LD_LIBRARY_PATH에 없다.

```bash
ldd debian/out/aapt2
# libbase.so.0 => not found
# libandroidfw.so.0 => not found
```

Maven cache 안으로 옮겨도 동작하도록 **RPATH를 박는다**:

```bash
patchelf --set-rpath '$ORIGIN:/usr/lib/aarch64-linux-gnu/android' debian/out/aapt2
```

`$ORIGIN`은 바이너리 자기 디렉토리(나중에 `libaapt2.so.0`을 같이 두기 위함).

### 3-4. SDK / Maven cache 양쪽에 배치

Gradle은 **Maven Central에서 다운로드한 aapt2**를 우선 사용한다. SDK
build-tools 안의 aapt2는 거의 안 본다. 따라서 둘 다 갱신해야 한다.

```bash
# (a) SDK build-tools 안의 aapt2 → 우리가 빌드한 ARM64로 교체
SDK=~/Android/Sdk/build-tools/35.0.0
mv $SDK/aapt2 $SDK/aapt2.x86-64.bak
cp ~/build-env/aapt2-source/.../debian/out/aapt2     $SDK/aapt2.bin
cp /usr/lib/aarch64-linux-gnu/android/libaapt2.so.0  $SDK/
cp /usr/lib/aarch64-linux-gnu/android/libandroidfw.so.0 $SDK/
# 간단 wrapper (LD_LIBRARY_PATH 보장 — RPATH로 이미 처리되지만 이중 안전망)
cat > $SDK/aapt2 <<'SH'
#!/bin/bash
exec "$(dirname "$0")/aapt2.bin" "$@"
SH
chmod +x $SDK/aapt2

# (b) Gradle Maven cache 안의 aapt2도 동일하게 교체
find ~/.gradle/caches -path '*aapt2-*-linux/aapt2' -print0 | \
  xargs -0 -I{} cp $SDK/aapt2.bin {}
```

### 3-5. `gradle.properties`로 명시적으로 우리가 만든 aapt2를 가리키기

```properties
android.aapt2FromMavenOverride=/home/siusiu/Android/Sdk/build-tools/35.0.0/aapt2
```

이 한 줄을 빠뜨리면 Gradle이 다음 실행 때 다시 x86-64 aapt2를 다운로드해서
덮어쓸 수 있다.
- 참고: <https://issuetracker.google.com/issues/253984817>
- 참고: <https://github.com/gradle/gradle/issues/22394>

---

## 4. compileSdk / targetSdk = 34 (35 아님)

### 4-1. 증상

처음에는 `compileSdk = 35`로 시작했다. 우리 ARM64 native aapt2(version `2.19`,
Android 14 베이스)는 API 35의 `framework-res.apk`를 처리할 때 다음을
일으킨다:

```
ERROR: RES_TABLE_TYPE_TYPE entry offsets overlap actual entry data
```

이는 API 35에서 ResourceTable의 sparse type entries 포맷이 바뀐 결과다.
aapt2 14 빌드는 그 포맷을 이해하지 못한다.
- 참고: <https://issuetracker.google.com/issues/302324111>
- 참고: <https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/libs/androidfw/ResourceTypes.cpp>

### 4-2. 해결 — 통째로 34로 다운그레이드

`android_app/app/build.gradle.kts`:
```kotlin
android {
    compileSdk = 34
    defaultConfig {
        targetSdk = 34
        // ...
    }
}
```
`AndroidManifest.xml`의 `tools:targetApi`도 34로.

### 4-3. 라이브러리도 다운그레이드 (compileSdk 34와 호환)

```
core-ktx                 1.15.0 → 1.13.1
lifecycle-runtime-ktx    2.8.7  → 2.8.4
lifecycle-viewmodel-ktx  2.8.7  → 2.8.4
activity-compose         1.9.3  → 1.9.2
compose-bom              2024.10.01 → 2024.09.03
navigation-compose       2.8.3  → 2.8.0
```

이걸 안 하면:
```
Dependency 'androidx.core:core-ktx:1.15.0' requires libraries and applications
that depend on it to compile against version 35 or later of the Android APIs.
```
- 참고: <https://developer.android.com/jetpack/androidx/releases/core>

> **장기적 해결**: aapt2를 Android 15(API 35) 소스에서 빌드하면 35로 다시 올릴
> 수 있다. 본 문서 작성 시점(Bookworm)엔 14 베이스가 최신이라 34로 고정.

---

## 5. `gradle.properties` — RPi5 메모리/I-O 최적화

```properties
## RAM 8GB, 다른 프로세스도 도는 RPi5 — daemon만으로도 1.5GB 사용 제한
org.gradle.jvmargs=-Xmx1536m -Dfile.encoding=UTF-8 -XX:+UseParallelGC

## OOM 회피 — 병렬 빌드 끔
org.gradle.parallel=false
org.gradle.caching=true
org.gradle.daemon=true
org.gradle.configureondemand=false

## 시스템 JDK 사용 강제
org.gradle.java.installations.auto-download=false
org.gradle.java.installations.paths=/usr/lib/jvm/java-21-openjdk-arm64

## AndroidX
android.useAndroidX=true
kotlin.code.style=official
android.nonTransitiveRClass=true

## ARM64 native aapt2 강제 사용 (§3 참고)
android.aapt2FromMavenOverride=/home/siusiu/Android/Sdk/build-tools/35.0.0/aapt2
```

> **함정**: `org.gradle.parallel=true`로 두면 Kotlin compile + KSP + AAPT2가
> 동시에 1.5GB씩 잡으려다 OOM-killer가 발동해 빌드가 무성의로 죽는다.
> RPi5 8GB에서는 false가 안전하다.

---

## 6. AGP 8.x BuildConfig 자동 생성 비활성화 이슈

### 증상
```
e: ... Unresolved reference 'BuildConfig'.
```
코드에서 `BuildConfig.DEBUG` 등을 참조했는데 클래스가 생성되지 않는다.

### 원인
**AGP 8.0부터 `buildConfig`는 기본값이 `false`**다.
- 참고: <https://developer.android.com/build/releases/gradle-plugin#default-changes>

### 해결
`android_app/app/build.gradle.kts`:
```kotlin
android {
    buildFeatures {
        compose = true
        buildConfig = true   // ← 이 줄 추가
    }
}
```

---

## 7. ADB ARM64 native — `mobile-mcp` / 디바이스 통신

### 7-1. 증상

```bash
$ANDROID_HOME/platform-tools/adb devices
x86_64-binfmt-P: Could not open '/lib64/ld-linux-x86-64.so.2': No such file or directory
```

원인: Google이 SDK platform-tools에 동봉하는 adb는 **x86-64 only**.

확인:
```bash
file $ANDROID_HOME/platform-tools/adb
# → ELF 64-bit LSB pie executable, x86-64
```

### 7-2. 해결 — Debian `adb` 패키지 사용 + 심볼릭 링크

Debian Bookworm은 ARM64 native로 컴파일된 `adb` (1.0.41, 34.0.5-debian)를
패키지로 제공한다.

```bash
sudo apt-get install -y adb fastboot
file /usr/bin/adb
# → ELF 64-bit LSB pie executable, ARM aarch64

# SDK 측도 ARM64로 — mobile-mcp / Android Studio가 SDK adb를 우선 찾기 때문
mv $ANDROID_HOME/platform-tools/adb $ANDROID_HOME/platform-tools/adb.x86-64.bak
ln -s /usr/bin/adb $ANDROID_HOME/platform-tools/adb
```

이후:
```bash
adb start-server
adb devices -l
# List of devices attached
# R3CY208ZAMV  device usb:3-1 product:pa3qksx model:SM_S938N device:pa3q transport_id:1
```

- 참고: <https://packages.debian.org/bookworm/adb>

### 7-3. USB 디버깅 권한 팝업이 안 뜰 때 (디바이스 측)

Galaxy 시리즈에서 한 번 "허용 안함"을 눌렀거나 캐시된 RSA 키가 박힌 상태:

1. 디바이스: 설정 → 개발자 옵션 → **USB 디버깅 권한 승인 취소** 탭
2. 호스트: `adb kill-server && adb start-server`
3. USB 케이블을 뽑았다가 다시 꽂는다 (반드시 데이터 케이블).
4. 디바이스에서 "이 컴퓨터의 RSA 키 지문" 팝업 → "항상 허용" 체크 → 확인.

> Galaxy S25 Ultra 특이사항: 충전 전용 케이블에서는 popup이 아예 안 뜬다.
> USB 모드를 "파일 전송(MTP)"이나 "PTP"로 바꾸면 데이터 모드로 전환된다.

---

## 8. 트러블슈팅 모음 (에러 메시지 → 해결책)

| 증상 / 에러 | 원인 | 해결 (§참조) |
|------------|------|-------------|
| `Failed to start AAPT2 process` / `error=8, Exec format error` | aapt2 x86-64 | §3 |
| `ERROR: ...libbase.so.0: cannot open shared object file` | aapt2 RPATH 미설정 | §3-3 |
| `RES_TABLE_TYPE_TYPE entry offsets overlap actual entry data` | aapt2 14 vs API 35 ARSC | §4 (compileSdk 34) |
| `Dependency 'androidx.core:core-ktx:1.15.0' requires ... compile against 35` | 라이브러리가 35 요구 | §4-3 (다운그레이드) |
| `Unresolved reference 'BuildConfig'` | AGP 8.x 기본 비활성 | §6 |
| `Toolchain installation '...' does not provide JAVA_COMPILER` | JDK 누락(JRE만) | `sudo apt install openjdk-21-jdk-headless` |
| `gradlew: not found` | wrapper 미생성 | `gradle wrapper --gradle-version 8.10.2` |
| `OutOfMemoryError: Java heap space` | 8GB 미만 / parallel=true | §5 (`-Xmx1536m`, `parallel=false`) |
| `x86_64-binfmt-P: Could not open '/lib64/ld-linux-x86-64.so.2'` | adb / aapt2 x86-64 | §7 / §3 |
| `error: device unauthorized` | 디바이스 측 RSA 키 미승인 | §7-3 |
| `INSTALL_FAILED_USER_RESTRICTED` | 디바이스 USB 설치 차단 | 설정 → 개발자 옵션 → "USB로 앱 설치 허용" |

---

## 9. 검증 / Sanity Check

빌드가 끝나면 다음을 확인한다:

```bash
# 1) APK가 만들어졌는지
file android_app/app/build/outputs/apk/debug/app-debug.apk
# → Zip archive data, ...

# 2) APK 안의 aapt2 산출물(arsc)이 정상인지
$ANDROID_HOME/build-tools/35.0.0/aapt2 dump resources \
    android_app/app/build/outputs/apk/debug/app-debug.apk | head
# (예외 없이 출력되면 OK)

# 3) 디바이스에 설치 + 실행
adb install -r android_app/app/build/outputs/apk/debug/app-debug.apk
adb shell am start -n com.example.rpiwifictrl/.MainActivity
adb shell pidof com.example.rpiwifictrl     # PID가 떠야 정상
```

본 환경에서의 빌드 시간 참고치(BUILD SUCCESSFUL):

| 단계 | 시간 |
|------|------|
| Clean assembleDebug (캐시 없음, daemon 콜드) | 7~12분 |
| Incremental assembleDebug (Kotlin 1~2개 파일 변경) | 1~2분 |
| aapt2 source build (Debian) | 약 35분 (1회성) |

---

## 10. 참고 URL (모두 본 작업에서 실제 참조함)

### Android 빌드 도구
- AGP 8.0 마이그레이션 (BuildConfig 기본값 변경): <https://developer.android.com/build/releases/gradle-plugin#default-changes>
- Android command line tools: <https://developer.android.com/tools>
- aapt2 Maven artifact: <https://maven.google.com/web/index.html?q=aapt2#com.android.tools.build:aapt2>
- aapt2 Gradle override property (`android.aapt2FromMavenOverride`):
  <https://issuetracker.google.com/issues/253984817>
  <https://github.com/gradle/gradle/issues/22394>

### aapt2 ARM64 관련
- Debian source package `android-platform-frameworks-base`: <https://packages.debian.org/sid/source/android-platform-frameworks-base>
- 실패한 우회: lzhiyong/aapt2-static — <https://github.com/lzhiyong/aapt2-static>
- 실패한 우회: qemu-user-static — <https://wiki.debian.org/QemuUserEmulation>
- 실패한 우회: dpkg multi-arch — <https://wiki.debian.org/Multiarch/HOWTO>
- API 35 ARSC sparse type entries 포맷 변경 (issue tracker):
  <https://issuetracker.google.com/issues/302324111>

### RPATH / patchelf
- patchelf: <https://github.com/NixOS/patchelf>
- ld.so RPATH `$ORIGIN`: <https://man7.org/linux/man-pages/man8/ld.so.8.html>

### ADB
- Debian `adb` 패키지: <https://packages.debian.org/bookworm/adb>
- Android adb USB 디바이스 인식 가이드: <https://developer.android.com/studio/run/device>

### 라이브러리 버전 매트릭스
- AndroidX core 릴리즈 노트: <https://developer.android.com/jetpack/androidx/releases/core>
- Compose BOM 매핑: <https://developer.android.com/jetpack/compose/bom/bom-mapping>
- AndroidX activity 릴리즈: <https://developer.android.com/jetpack/androidx/releases/activity>
- AndroidX lifecycle 릴리즈: <https://developer.android.com/jetpack/androidx/releases/lifecycle>
- AndroidX navigation 릴리즈: <https://developer.android.com/jetpack/androidx/releases/navigation>

### Gradle / JDK
- Gradle 8.10 릴리즈 노트: <https://docs.gradle.org/8.10/release-notes.html>
- Gradle JVM 메모리 튜닝: <https://docs.gradle.org/current/userguide/build_environment.html>
- Java toolchain auto-detection: <https://docs.gradle.org/current/userguide/toolchains.html>

---

## 11. 다른 RPi 장비로 이식 시 체크리스트

새 RPi에서 본 프로젝트를 처음 빌드한다면 위에서 아래로:

- [ ] §0 — `apt install` 묶음 + Android SDK + Gradle wrapper
- [ ] §3-2/3-3/3-4 — Debian source로 aapt2 빌드 → patchelf RPATH → SDK + Maven cache 두 군데에 배치
- [ ] §3-5 — `gradle.properties`에 `android.aapt2FromMavenOverride` 명시
- [ ] §4 — `compileSdk = 34`, `targetSdk = 34` 확인 (API 35로 올린 적 있다면 라이브러리도 같이 다운그레이드)
- [ ] §5 — `gradle.properties`의 `-Xmx1536m`, `parallel=false`
- [ ] §6 — `buildConfig = true`
- [ ] §7 — `apt install adb` + SDK adb를 `/usr/bin/adb` 심볼릭 링크
- [ ] §9 — `./gradlew assembleDebug` → `app-debug.apk` 생성 확인 → `adb install` → 앱 실행

---

## 부록 A. 본 작업에서 실제로 만든 파일 (커밋 단위)

| 영역 | 경로 | 비고 |
|------|------|------|
| RPi 측 패키지 코드 | `rpi_service/src/...` | Python 3, BlueZ + nmcli |
| RPi 설치 스크립트 | `install.sh` | 한 번에 BlueZ + polkit + systemd 등록 |
| systemd 유닛 | `systemd/rpi-wifi-control.service` | |
| Android 앱 | `android_app/app/...` | Kotlin + Compose + Hilt |
| Gradle 프로젝트 설정 | `android_app/{build,settings,gradle}.gradle.kts`, `gradle.properties` | RPi5 최적화 (§5) |
| 본 문서 | `docs/RPI5_ANDROID_BUILD_GUIDE.md` | (이 파일) |
| 시스템 설계 / 메시지 프로토콜 | `docs/plans/2026-04-25-rpi-wifi-control-design.md` | |
| 작업 분담 plan | `docs/plans/2026-04-25-rpi-wifi-control-plan.md` | |
