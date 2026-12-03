# Фотометрия HAT-P-7 из архива Kepler

Источник — наблюдения **Kepler Q1**, long cadence, объект **KIC 10666592**. Полный архивный продукт сохранён в исходном виде. Идентификатор и квартал записаны в заголовке FITS. [Kepler в архиве MAST](https://archive.stsci.edu/missions-and-data/kepler) · [Исходный файл из публичного архива STScI](https://stpubdata.s3.amazonaws.com/kepler/public/lightcurves/0106/010666592/kplr010666592-2009166043257_llc.fits)

Из 1639 строк таблицы взяты 1434 измерения с `SAP_QUALITY == 0`, конечным `TIME` и конечным положительным `PDCSAP_FLUX`. Поток поделён на медиану оставшихся измерений. Время сохраняется в исходных единицах Kepler — сутки относительно BJD 2454833. Наблюдаемый промежуток от первой до последней точки составляет **33,47 суток**. Пропуски остаются в данных.

| Файл | Применение |
|---|---|
| [Оригинал FITS](kplr010666592-2009166043257_llc.fits) | Содержит метаданные и полный набор исходных столбцов |
| [CSV для загрузки](hat-p-7-q1.csv) | Две колонки `time,flux` для браузера и ноутбука |
| [Конвертер](../../tools/prepare_kepler.py) | Проверяет SHA-256 оригинала, считывает имена и форматы его столбцов, применяет фильтр и записывает CSV |

SHA-256 исходного FITS — `37faa7dc82fa5d9ec6d794369d93def0d78a49c91e61cf19bb4cafe571bb8f6c`. Для воспроизведения из корня проекта выполни `python tools/prepare_kepler.py`.

Данные собраны миссией Kepler и предоставлены архивом MAST в Space Telescope Science Institute. Финансирование миссии Kepler обеспечивала NASA Science Mission Directorate. Для сравнения с результатом поиска использован опубликованный период HAT-P-7 b. [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/overview/HAT-P-7)
