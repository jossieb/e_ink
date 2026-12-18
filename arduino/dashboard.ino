
#include <WiFi.h>
#include <HTTPClient.h>
#include <PNGdec.h>
#include "TFT_eSPI.h"

// ==================================================
// E-INK E1001 - PNG dashboard via WiFi
// ==================================================

const char* ssid = <YOUR SSID>;
const char* password = <YOUR WIFI PASSWD>;

const char* imageURL = <YOUR IMG LOCATION>;

#define LOG Serial1

#define SCREEN_WIDTH  800
#define SCREEN_HEIGHT 480

#define MAX_IMAGE_WIDTH 800

#define REFRESH_INTERVAL 3600000UL  // 1 uur

EPaper epaper;
PNG png;

uint8_t* imageData = nullptr;

unsigned long lastRefresh = 0;

// ==================================================
// PNG tekenfunctie
// ==================================================

int pngDraw(PNGDRAW *pDraw)
{
    uint16_t lineBuffer[MAX_IMAGE_WIDTH];

    png.getLineAsRGB565(
        pDraw,
        lineBuffer,
        PNG_RGB565_BIG_ENDIAN,
        0xffffffff
    );

    int y = pDraw->y;

    if (y < 0 || y >= SCREEN_HEIGHT) return 1;

    for (int x = 0; x < pDraw->iWidth; x++)
    {
        if (x >= SCREEN_WIDTH) break;

        uint16_t pixel = lineBuffer[x];

        // RGB565 omzetten naar helderheid
        uint8_t r = ((pixel >> 11) & 0x1F) * 255 / 31;
        uint8_t g = ((pixel >> 5) & 0x3F) * 255 / 63;
        uint8_t b = (pixel & 0x1F) * 255 / 31;

        uint16_t brightness =
            (299 * r + 587 * g + 114 * b) / 1000;

        uint16_t color =
            (brightness < 128) ? TFT_BLACK : TFT_WHITE;

        epaper.drawPixel(x, y, color);
    }

    return 1;
}

// ==================================================
// WiFi verbinden
// ==================================================

bool connectWiFi()
{
    if (WiFi.status() == WL_CONNECTED)
        return true;

    LOG.println("Wifi verbinden...");

    WiFi.begin(ssid, password);

    unsigned long start = millis();

    while (WiFi.status() != WL_CONNECTED)
    {
        delay(500);
        LOG.print(".");

        if (millis() - start > 30000)
        {
            LOG.println("\nWifi timeout");
            return false;
        }
    }

    LOG.println("\nWifi verbonden!");
    LOG.println(WiFi.localIP());

    return true;
}

// ==================================================
// PNG ophalen en weergeven
// ==================================================

bool downloadAndDisplay()
{
    LOG.println("\nMyRa dashboard ophalen...");

    if (!connectWiFi())
        return false;

    HTTPClient http;

    http.setTimeout(15000);

    http.begin(imageURL);

    int httpCode = http.GET();

    LOG.printf("HTTP status: %d\n", httpCode);

    if (httpCode != HTTP_CODE_OK)
    {
        http.end();
        return false;
    }

    int fileSize = http.getSize();

    LOG.printf("PNG grootte: %d bytes\n", fileSize);

    if (fileSize <= 0 || fileSize > 1024 * 1024)
    {
        LOG.println("Ongeldige bestandsgrootte");
        http.end();
        return false;
    }

    imageData = (uint8_t*)ps_malloc(fileSize);

    if (!imageData)
    {
        LOG.println("PSRAM allocatie mislukt");
        http.end();
        return false;
    }

    WiFiClient* stream = http.getStreamPtr();

    stream->setTimeout(10000);

    int received = 0;

    while (received < fileSize)
    {
        int count = stream->readBytes(
            (char*)imageData + received,
            fileSize - received
        );

        if (count <= 0)
            break;

        received += count;
    }

    http.end();

    LOG.printf("Ontvangen: %d bytes\n", received);

    if (received != fileSize)
    {
        LOG.println("Download onvolledig");
        free(imageData);
        imageData = nullptr;
        return false;
    }

    // PNG openen vanuit PSRAM
    int rc = png.openRAM(imageData, received, pngDraw);

    if (rc != PNG_SUCCESS)
    {
        LOG.printf("PNG openen mislukt: %d\n", rc);
        free(imageData);
        imageData = nullptr;
        return false;
    }

    LOG.printf(
        "PNG afmetingen: %d x %d\n",
        png.getWidth(),
        png.getHeight()
    );

    if (png.getWidth() != SCREEN_WIDTH ||
        png.getHeight() != SCREEN_HEIGHT)
    {
        LOG.println("PNG heeft niet de juiste afmetingen");
        png.close();
        free(imageData);
        imageData = nullptr;
        return false;
    }

    LOG.println("PNG decoderen...");

    epaper.fillScreen(TFT_WHITE);

    rc = png.decode(NULL, 0);

    png.close();

    if (rc != PNG_SUCCESS)
    {
        LOG.printf("PNG decode fout: %d\n", rc);
        free(imageData);
        imageData = nullptr;
        return false;
    }

    LOG.println("E-paper verversen...");

    epaper.update();

    free(imageData);
    imageData = nullptr;

    LOG.println("MyRa dashboard bijgewerkt!");

    return true;
}

// ==================================================
// Setup
// ==================================================

void setup()
{
    LOG.begin(115200, SERIAL_8N1, 44, 43);

    delay(2000);

    LOG.println("\nMyRa E1001 gestart");

    LOG.printf(
        "PSRAM beschikbaar: %lu KB\n",
        (unsigned long)(ESP.getPsramSize() / 1024)
    );

    epaper.begin();

    epaper.fillScreen(TFT_WHITE);
    epaper.update();

    downloadAndDisplay();

    lastRefresh = millis();
}

// ==================================================
// Loop: ieder uur verversen
// ==================================================

void loop()
{
    if (millis() - lastRefresh >= REFRESH_INTERVAL)
    {
        lastRefresh = millis();

        downloadAndDisplay();
    }

    delay(1000);
}
