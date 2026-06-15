// ==UserScript==
// @name         贝壳房源信息收集器 v2 (成交/在售三模式 + 推送)
// @namespace    http://tampermonkey.net/
// @version      2.5
// @description  在浏览贝壳(ke.com)时，自动收集房源信息，并支持推送到项目API接口。
// @author       CodeDust
// @match        https://*.ke.com/chengjiao/*
// @match        https://*.ke.com/ershoufang/*
// @grant        GM_setValue
// @grant        GM_getValue
// @grant        GM_addStyle
// @grant        GM_xmlhttpRequest
// @connect      *
// @license
// @downloadURL https://update.greasyfork.org/scripts/542839/%E8%B4%9D%E5%A3%B3%E6%88%BF%E6%BA%90%E4%BF%A1%E6%81%AF%E6%94%B6%E9%9B%86%E5%99%A8%20v2%20%28%E6%88%90%E4%BA%A4%E5%9C%A8%E5%94%AE%E4%B8%89%E6%A8%A1%E5%BC%8F%20%2B%20%E6%8E%A8%E9%80%81%29.user.js
// @updateURL https://update.greasyfork.org/scripts/542839/%E8%B4%9D%E5%A3%B3%E6%88%BF%E6%BA%90%E4%BF%A1%E6%81%AF%E6%94%B6%E9%9B%86%E5%99%A8%20v2%20%28%E6%88%90%E4%BA%A4%E5%9C%A8%E5%94%AE%E4%B8%89%E6%A8%A1%E5%BC%8F%20%2B%20%E6%8E%A8%E9%80%81%29.meta.js
// ==/UserScript==

(function () {
    'use strict';

    const STORAGE_KEYS = {
        CHENGJIAO: 'beike_chengjiao_data',
        ERSHOUFANG: 'beike_ershoufang_data',
        ERSHOUFANG_LIST: 'beike_ershoufang_list_data',
        PUSH_CONFIG: 'beike_push_config'
    };

    const LOG_PREFIX = '[贝壳收集器]';

    function log(...args) {
        console.log(LOG_PREFIX, ...args);
    }

    function logWarn(...args) {
        console.warn(LOG_PREFIX, ...args);
    }

    function logError(...args) {
        console.error(LOG_PREFIX, ...args);
    }

    function safeParseFloat(val) {
        if (val === null || val === undefined || val === '') return NaN;
        const num = parseFloat(String(val).replace(/,/g, ''));
        return num;
    }

    function safeParseInt(val) {
        if (val === null || val === undefined || val === '') return NaN;
        const num = parseInt(String(val).replace(/,/g, ''), 10);
        return num;
    }

    function waitForElement(selector, timeout = 5000) {
        return new Promise((resolve) => {
            const el = document.querySelector(selector);
            if (el) { resolve(el); return; }

            const observer = new MutationObserver(() => {
                const el = document.querySelector(selector);
                if (el) {
                    observer.disconnect();
                    resolve(el);
                }
            });
            observer.observe(document.body, { childList: true, subtree: true });

            setTimeout(() => {
                observer.disconnect();
                resolve(null);
            }, timeout);
        });
    }

    function parseLayoutString(layout) {
        const result = { rooms: 0, halls: 0, baths: 0 };
        if (!layout) return result;

        const roomMatch = layout.match(/(\d+)室/);
        const hallMatch = layout.match(/(\d+)厅/);
        const bathMatch = layout.match(/(\d+)卫/);

        if (roomMatch) result.rooms = parseInt(roomMatch[1]);
        if (hallMatch) result.halls = parseInt(hallMatch[1]);
        if (bathMatch) result.baths = parseInt(bathMatch[1]);

        return result;
    }

    function main() {
        log('贝壳房源信息收集脚本 (v2.5) 已启动！');
        createUI();
        routePage();
    }

    function routePage() {
        const url = window.location.href;
        if (url.includes('/chengjiao/')) {
            log('进入成交列表页模式');
            handleChengjiaoListPage();
        } else if (url.includes('/ershoufang/') && url.endsWith('.html')) {
            log('进入在售详情页模式');
        } else if (url.includes('/ershoufang/') && !url.endsWith('.html')) {
            log('进入在售列表页模式');
        }
    }

    function scrapeFloorPlanImages() {
        const imageUrls = [];

        try {
            const strategies = [
                () => {
                    const items = document.querySelectorAll('li[data-desc="户型图"] img, li[data-desc="户型"] img');
                    items.forEach(img => {
                        const url = img.getAttribute('data-original') || img.getAttribute('data-src') || img.getAttribute('src') || '';
                        if (url) imageUrls.push(url);
                    });
                    return items.length > 0;
                },
                () => {
                    const containers = document.querySelectorAll('.plan-image img, .plan-image-list img, .plan-img img');
                    containers.forEach(img => {
                        const url = img.getAttribute('data-original') || img.getAttribute('data-src') || img.getAttribute('src') || '';
                        if (url) imageUrls.push(url);
                    });
                    return containers.length > 0;
                },
                () => {
                    const allTabs = document.querySelectorAll('.tab-cont, .tab-cont-item, [data-type="plan"]');
                    allTabs.forEach(tab => {
                        const heading = tab.querySelector('.tab-title, .title, h3, h4');
                        if (heading && (heading.innerText.includes('户型图') || heading.innerText.includes('户型'))) {
                            tab.querySelectorAll('img').forEach(img => {
                                const url = img.getAttribute('data-original') || img.getAttribute('data-src') || img.getAttribute('src') || '';
                                if (url) imageUrls.push(url);
                            });
                        }
                    });
                    return imageUrls.length > 0;
                },
                () => {
                    const sectionHeaders = document.querySelectorAll('.module-title, .title-wrap h2, .panel-title');
                    for (const header of sectionHeaders) {
                        if (header.innerText.includes('户型') || header.innerText.includes('户型图')) {
                            const parent = header.closest('.module, .panel, .section') || header.parentElement;
                            if (parent) {
                                parent.querySelectorAll('img').forEach(img => {
                                    const url = img.getAttribute('data-original') || img.getAttribute('data-src') || img.getAttribute('src') || '';
                                    if (url && !url.includes('icon') && !url.includes('logo') && !url.includes('avatar')) {
                                        imageUrls.push(url);
                                    }
                                });
                            }
                            return true;
                        }
                    }
                    return false;
                }
            ];

            for (const strategy of strategies) {
                if (strategy()) break;
            }

            const normalized = imageUrls
                .map(url => {
                    if (url.startsWith('//')) return 'https:' + url;
                    if (url.startsWith('/')) return window.location.origin + url;
                    return url;
                })
                .filter(url => {
                    if (!url.startsWith('http')) return false;
                    const ext = url.split('?')[0].toLowerCase();
                    return /\.(jpg|jpeg|png|webp|gif|bmp)/.test(ext) || url.includes('ke.com') || url.includes('lianjia.com');
                });

            const unique = [...new Set(normalized)];

            log(`户型图抓取结果: 找到 ${unique.length} 张户型图`);
            return unique;
        } catch (e) {
            logError('户型图抓取失败:', e);
            return [];
        }
    }

    function scrapeAllPropertyImages() {
        const imageUrls = [];

        try {
            const imgContainers = document.querySelectorAll(
                '.img-wrap img, .album-wrap img, .house-image-box img, .overview img'
            );
            imgContainers.forEach(img => {
                const url = img.getAttribute('data-original') || img.getAttribute('data-src') || img.getAttribute('src') || '';
                if (url) imageUrls.push(url);
            });

            const normalized = imageUrls
                .map(url => {
                    if (url.startsWith('//')) return 'https:' + url;
                    if (url.startsWith('/')) return window.location.origin + url;
                    return url;
                })
                .filter(url => url.startsWith('http'));

            return [...new Set(normalized)];
        } catch (e) {
            logError('房源图片抓取失败:', e);
            return [];
        }
    }

    async function saveErshoufangDetail() {
        log('开始抓取在售房源详情...');

        const getText = (selector) => {
            try {
                return document.querySelector(selector)?.innerText.trim() || '';
            } catch (e) {
                logWarn(`选择器 ${selector} 获取失败:`, e.message);
                return '';
            }
        };
        const getFromInfoList = (label) => {
            try {
                const allLi = document.querySelectorAll('.base .content li, .transaction .content li');
                for (const li of allLi) {
                    if (li.querySelector('.label')?.innerText === label) {
                        const clone = li.cloneNode(true);
                        clone.querySelector('.label')?.remove();
                        return clone.innerText.trim();
                    }
                }
                return '';
            } catch (e) {
                logWarn(`获取 ${label} 失败:`, e.message);
                return '';
            }
        };

        const rawData = {
            title: getText('h1.main'),
            totalPrice: getText('.price .total'),
            unitPrice: getText('.unitPriceValue'),
            community: getText('.communityName > a.info') || getText('.communityName a.info'),
            fullArea: getText('.areaName > .info') || getText('.areaName .info'),
            tags: Array.from(document.querySelectorAll('.tags .content .tag')).map(el => el.innerText.trim()).join(' | '),
            followerCount: getText('#favCount'),
            layout: getFromInfoList('房屋户型'),
            floor: getFromInfoList('所在楼层'),
            grossArea: getFromInfoList('建筑面积'),
            innerArea: getFromInfoList('套内面积'),
            structure: getFromInfoList('户型结构'),
            buildingType: getFromInfoList('建筑类型'),
            direction: getFromInfoList('房屋朝向'),
            decoration: getFromInfoList('装修情况'),
            elevatorRatio: getFromInfoList('梯户比例'),
            listDate: getFromInfoList('挂牌时间'),
            ownership: getFromInfoList('交易权属'),
            lastTrade: getFromInfoList('上次交易'),
            usage: getFromInfoList('房屋用途'),
            propertyAge: getFromInfoList('房屋年限'),
            propertyRight: getFromInfoList('产权所属'),
            mortgage: getFromInfoList('抵押信息'),
            heating: getFromInfoList('供暖方式'),
            yearAndBuildTypeFromSubInfo: getText('.houseInfo .area .subInfo'),
        };

        const floorPlanImages = scrapeFloorPlanImages();
        const allPropertyImages = scrapeAllPropertyImages();
        const combinedImages = [...new Set([...floorPlanImages, ...allPropertyImages])];

        const formatted = {};
        formatted['标题'] = rawData.title;
        formatted['小区'] = rawData.community;

        const areaParts = rawData.fullArea.split(/\s+/).filter(Boolean);
        formatted['区域'] = areaParts[0] || 'N/A';
        formatted['商圈'] = areaParts[1] || 'N/A';

        const totalVal = safeParseFloat(rawData.totalPrice);
        formatted['总价(万)'] = !isNaN(totalVal) ? totalVal : 'N/A';

        const unitVal = safeParseInt(rawData.unitPrice);
        formatted['单价(元/平)'] = !isNaN(unitVal) ? unitVal : 'N/A';

        formatted['户型'] = rawData.layout;
        formatted['建筑面积(㎡)'] = !isNaN(safeParseFloat(rawData.grossArea)) ? safeParseFloat(rawData.grossArea) : 'N/A';
        formatted['套内面积(㎡)'] = !isNaN(safeParseFloat(rawData.innerArea)) ? safeParseFloat(rawData.innerArea) : 'N/A';
        formatted['朝向'] = rawData.direction;
        formatted['装修'] = rawData.decoration;
        formatted['楼层'] = rawData.floor ? rawData.floor.split('咨询楼层')[0].trim() : 'N/A';

        if (rawData.yearAndBuildTypeFromSubInfo) {
            const yearMatch = rawData.yearAndBuildTypeFromSubInfo.match(/(\d{4})年建/);
            formatted['年代'] = yearMatch ? parseInt(yearMatch[1]) : 'N/A';
            const buildTypeMatch = rawData.yearAndBuildTypeFromSubInfo.match(/建\/(.+)/);
            formatted['建筑类型'] = buildTypeMatch ? buildTypeMatch[1].trim() : 'N/A';
        } else {
            formatted['年代'] = 'N/A';
            formatted['建筑类型'] = rawData.buildingType;
        }

        formatted['户型结构'] = rawData.structure;
        formatted['梯户比例'] = rawData.elevatorRatio;
        formatted['挂牌时间'] = rawData.listDate;
        formatted['交易权属'] = rawData.ownership;
        formatted['上次交易'] = rawData.lastTrade;
        formatted['房屋用途'] = rawData.usage;
        formatted['房屋年限'] = rawData.propertyAge;
        formatted['产权所属'] = rawData.propertyRight;
        formatted['抵押信息'] = rawData.mortgage ? rawData.mortgage.replace(/\s*查看详情\s*/g, '').trim() : '';
        formatted['供暖方式'] = rawData.heating;
        formatted['房源标签'] = rawData.tags;
        const followerVal = safeParseInt(rawData.followerCount);
        formatted['关注人数'] = !isNaN(followerVal) ? followerVal : 0;
        formatted['详情链接'] = window.location.href;
        formatted['户型图'] = floorPlanImages;
        formatted['图片链接'] = combinedImages;

        let allData = JSON.parse(GM_getValue(STORAGE_KEYS.ERSHOUFANG) || '{}');
        allData[window.location.href] = formatted;
        GM_setValue(STORAGE_KEYS.ERSHOUFANG, JSON.stringify(allData));

        const count = Object.keys(allData).length;
        updateButtonCount('ershoufang', count);
        const saveBtn = document.getElementById('gemini-save-ershoufang-btn');
        saveBtn.innerText = '已保存!';
        saveBtn.style.backgroundColor = '#67c23a';
        setTimeout(() => {
            saveBtn.innerText = '一键保存本页信息';
            saveBtn.style.backgroundColor = '#409EFF';
        }, 1500);

        log('在售房源保存成功:', formatted);
        log(`户型图: ${floorPlanImages.length} 张, 全部图片: ${combinedImages.length} 张`);
    }

    function handleChengjiaoListPage() {
        let allCollectedData = JSON.parse(GM_getValue(STORAGE_KEYS.CHENGJIAO) || '{}');
        const items = document.querySelectorAll('ul.listContent > li');
        if (items.length === 0) return;

        log(`在成交列表找到 ${items.length} 个房源，开始处理...`);
        items.forEach(item => {
            try {
                const titleElement = item.querySelector('div.info > div.title > a');
                if (!titleElement) return;

                const getText = (selector) => {
                    try {
                        return item.querySelector(selector)?.innerText.trim() || '';
                    } catch (e) { return ''; }
                };
                const rawHouseData = {
                    title: getText('div.info > div.title > a'),
                    detailUrl: titleElement.href,
                    houseInfo: getText('div.houseInfo'),
                    positionInfo: getText('div.positionInfo'),
                    dealDate: getText('div.dealDate'),
                    totalPrice: getText('div.totalPrice span.number'),
                    unitPrice: getText('div.unitPrice span.number'),
                    dealCycleInfo: getText('div.dealCycleInfo .dealCycleTxt')
                };

                const formattedData = parseChengjiaoData(rawHouseData);
                allCollectedData[formattedData.详情链接] = formattedData;
            } catch (e) {
                logError('处理成交房源项失败:', e);
            }
        });

        GM_setValue(STORAGE_KEYS.CHENGJIAO, JSON.stringify(allCollectedData));
        const finalCount = Object.keys(allCollectedData).length;
        log(`处理完毕！目前总共收集了 ${finalCount} 条成交房源信息。`);
        updateButtonCount('chengjiao', finalCount);
    }

    function parseChengjiaoData(rawData) {
        const formatted = {
            '小区名称': 'N/A', '户型': 'N/A', '面积(㎡)': 'N/A', '详情链接': rawData.detailUrl,
            '成交日期': rawData.dealDate, '成交总价(万)': rawData.totalPrice, '成交单价(元/平)': rawData.unitPrice,
            '朝向': 'N/A', '装修': 'N/A', '楼层信息': 'N/A', '建成年代': 'N/A',
            '房屋结构': 'N/A', '挂牌价(万)': 'N/A', '成交周期(天)': 'N/A'
        };

        if (rawData.title) {
            const titleParts = rawData.title.split(/\s+/).filter(Boolean);
            if (titleParts.length >= 3) {
                const areaVal = safeParseFloat(titleParts[titleParts.length - 1]);
                formatted['面积(㎡)'] = !isNaN(areaVal) ? areaVal : 'N/A';
                formatted['户型'] = titleParts[titleParts.length - 2];
                formatted['小区名称'] = titleParts.slice(0, -2).join(' ');
            } else { formatted['小区名称'] = rawData.title; }
        }
        if (rawData.houseInfo && rawData.houseInfo.includes('|')) {
            const parts = rawData.houseInfo.split('|').map(p => p.trim());
            for (const part of parts) {
                if (/^[东南西北\s]+$/.test(part)) {
                    formatted['朝向'] = part;
                } else if (/^[简精毛坯其他装]+$/.test(part) || part === '精装' || part === '简装' || part === '毛坯' || part === '其他') {
                    formatted['装修'] = part;
                } else if (/\d+室/.test(part)) {
                    formatted['户型'] = part;
                } else if (/平米|㎡/.test(part)) {
                    const areaVal = safeParseFloat(part);
                    formatted['面积(㎡)'] = !isNaN(areaVal) ? areaVal : 'N/A';
                }
            }
        } else { formatted['朝向'] = rawData.houseInfo; }
        if (rawData.positionInfo) {
            const parts = rawData.positionInfo.split(/\s+/).filter(Boolean);
            formatted['楼层信息'] = parts[0] || 'N/A';
            const yearAndStructurePart = parts.find(p => p.includes('年'));
            if (yearAndStructurePart) {
                const yearMatch = yearAndStructurePart.match(/(\d{4})年/);
                if (yearMatch) formatted['建成年代'] = parseInt(yearMatch[1]);
                const structureMatch = yearAndStructurePart.match(/年(.+)/);
                if (structureMatch) formatted['房屋结构'] = structureMatch[1].trim();
            }
        }
        if (rawData.dealCycleInfo) {
            let match;
            match = rawData.dealCycleInfo.match(/挂牌(\d+\.?\d*)万/);
            if (match) formatted['挂牌价(万)'] = parseFloat(match[1]);
            match = rawData.dealCycleInfo.match(/成交周期(\d+)天/);
            if (match) formatted['成交周期(天)'] = parseInt(match[1]);
        }
        return formatted;
    }

    function saveErshoufangListPage() {
        log('开始抓取在售列表页房源...');

        let allCollectedData = JSON.parse(GM_getValue(STORAGE_KEYS.ERSHOUFANG_LIST) || '{}');
        const items = document.querySelectorAll('ul.sellListContent > li.clear');

        if (items.length === 0) {
            alert('未找到房源信息！');
            return;
        }

        log(`在在售列表找到 ${items.length} 个房源，开始处理...`);

        let savedCount = 0;
        let skippedCount = 0;

        items.forEach(item => {
            try {
                const titleElement = item.querySelector('div.info > div.title > a');
                if (!titleElement) {
                    skippedCount++;
                    return;
                }

                const getText = (selector) => {
                    try {
                        return item.querySelector(selector)?.innerText.trim() || '';
                    } catch (e) { return ''; }
                };

                const community = getText('div.address .positionInfo a');

                if (!community || community.trim() === '') {
                    skippedCount++;
                    return;
                }

                const rawData = {
                    title: getText('div.info > div.title > a'),
                    detailUrl: titleElement.href,
                    community: community,
                    houseInfo: getText('div.houseInfo'),
                    followInfo: getText('div.followInfo'),
                    totalPrice: getText('div.priceInfo .totalPrice span:not(i)'),
                    unitPrice: getText('div.priceInfo .unitPrice span'),
                    tags: Array.from(item.querySelectorAll('div.tag span')).map(el => el.innerText.trim()).join(' | ')
                };

                const formattedData = parseErshoufangListData(rawData);
                allCollectedData[formattedData.详情链接] = formattedData;
                savedCount++;
            } catch (e) {
                logError('处理列表房源项失败:', e);
                skippedCount++;
            }
        });

        log(`处理完毕！保存 ${savedCount} 条，跳过 ${skippedCount} 条`);

        GM_setValue(STORAGE_KEYS.ERSHOUFANG_LIST, JSON.stringify(allCollectedData));
        const finalCount = Object.keys(allCollectedData).length;
        log(`目前总共收集了 ${finalCount} 条在售列表房源信息。`);

        updateButtonCount('ershoufang-list', finalCount);
        const saveBtn = document.getElementById('gemini-save-ershoufang-list-btn');
        saveBtn.innerText = '已保存!';
        saveBtn.style.backgroundColor = '#67c23a';
        setTimeout(() => {
            saveBtn.innerText = '一键保存本页房源';
            saveBtn.style.backgroundColor = '#409EFF';
        }, 1500);
    }

    function parseErshoufangListData(rawData) {
        const formatted = {
            '标题': rawData.title,
            '小区': rawData.community,
            '总价(万)': 'N/A',
            '单价(元/平)': 'N/A',
            '户型': 'N/A',
            '建筑面积(㎡)': 'N/A',
            '朝向': 'N/A',
            '楼层': 'N/A',
            '年代': 'N/A',
            '装修': 'N/A',
            '关注人数': 'N/A',
            '发布时间': 'N/A',
            '房源标签': rawData.tags,
            '详情链接': rawData.detailUrl
        };

        if (rawData.totalPrice) {
            const val = safeParseFloat(rawData.totalPrice);
            formatted['总价(万)'] = !isNaN(val) ? val : 'N/A';
        }

        if (rawData.unitPrice) {
            const unitPriceMatch = rawData.unitPrice.match(/([\d,]+)/);
            if (unitPriceMatch) {
                const val = safeParseInt(unitPriceMatch[1]);
                formatted['单价(元/平)'] = !isNaN(val) ? val : 'N/A';
            }
        }

        if (rawData.houseInfo) {
            const parts = rawData.houseInfo.split('|').map(p => p.trim());

            for (const part of parts) {
                if (!part) continue;

                if (/\d+室/.test(part)) {
                    const layoutMatch = part.match(/(\d+室\d+厅)/);
                    formatted['户型'] = layoutMatch ? layoutMatch[1] : part;
                } else if (/平米|㎡/.test(part) || /^\d+\.?\d*$/.test(part)) {
                    const areaMatch = part.match(/(\d+\.?\d*)/);
                    if (areaMatch) {
                        const val = safeParseFloat(areaMatch[1]);
                        formatted['建筑面积(㎡)'] = !isNaN(val) ? val : 'N/A';
                    }
                } else if (/楼层/.test(part)) {
                    formatted['楼层'] = part.replace(/\s*\(.*?\)\s*/, '').trim();
                } else if (/年建/.test(part) || /^\d{4}年$/.test(part)) {
                    const yearMatch = part.match(/(\d{4})年/);
                    if (yearMatch) formatted['年代'] = parseInt(yearMatch[1]);
                } else if (/^[东南西北\s]+$/.test(part)) {
                    formatted['朝向'] = part;
                } else if (part === '精装' || part === '简装' || part === '毛坯' || part === '其他') {
                    formatted['装修'] = part;
                }
            }
        }

        if (rawData.followInfo) {
            const followMatch = rawData.followInfo.match(/(\d+)人关注/);
            if (followMatch) {
                formatted['关注人数'] = parseInt(followMatch[1]);
            }

            const publishMatch = rawData.followInfo.match(/\/\s*(.+?)发布/);
            if (publishMatch) {
                formatted['发布时间'] = publishMatch[1].trim();
            }
        }

        return formatted;
    }

    function createUI() {
        const url = window.location.href;
        const container = document.createElement('div');
        let buttonsHtml = '';

        if (url.includes('/ershoufang/') && url.endsWith('.html')) {
            buttonsHtml = `
                <div id="gemini-ershoufang-panel">
                    <button class="gemini-save-btn" id="gemini-save-ershoufang-btn">一键保存本页信息</button>
                    <button class="gemini-push-btn" id="gemini-push-ershoufang-btn">推送房源</button>
                    <div class="gemini-main-btn" id="gemini-download-ershoufang-btn" title="点击下载已收集的在售详情信息">
                        <span>在售详情</span>
                        <span class="gemini-data-count" id="gemini-ershoufang-count">0</span>
                    </div>
                    <button class="gemini-clear-btn" id="gemini-clear-ershoufang-btn" title="清空所有已收集的在售详情数据">清空</button>
                </div>`;
        } else if (url.includes('/ershoufang/') && !url.endsWith('.html')) {
            buttonsHtml = `
                <div id="gemini-ershoufang-list-panel">
                    <button class="gemini-save-btn" id="gemini-save-ershoufang-list-btn">一键保存本页房源</button>
                    <button class="gemini-push-btn" id="gemini-push-ershoufang-list-btn">推送全部</button>
                    <div class="gemini-main-btn" id="gemini-download-ershoufang-list-btn" title="点击下载已收集的在售列表信息">
                        <span>在售列表</span>
                        <span class="gemini-data-count" id="gemini-ershoufang-list-count">0</span>
                    </div>
                    <button class="gemini-clear-btn" id="gemini-clear-ershoufang-list-btn" title="清空所有已收集的在售列表数据">清空</button>
                </div>`;
        } else if (url.includes('/chengjiao/')) {
            buttonsHtml = `
                <div id="gemini-chengjiao-panel">
                    <div class="gemini-main-btn" id="gemini-download-chengjiao-btn" title="点击下载已收集的成交信息">
                        <span>成交</span>
                        <span class="gemini-data-count" id="gemini-chengjiao-count">0</span>
                    </div>
                    <button class="gemini-clear-btn" id="gemini-clear-chengjiao-btn" title="清空所有已收集的成交数据">清空</button>
                </div>`;
        }

        container.innerHTML = buttonsHtml;
        document.body.appendChild(container);

        createConfigPanel();

        if (url.includes('/ershoufang/') && url.endsWith('.html')) {
            document.getElementById('gemini-save-ershoufang-btn').addEventListener('click', saveErshoufangDetail);
            document.getElementById('gemini-download-ershoufang-btn').addEventListener('click', () => downloadData('ershoufang'));
            document.getElementById('gemini-clear-ershoufang-btn').addEventListener('click', () => clearData('ershoufang'));
            document.getElementById('gemini-push-ershoufang-btn').addEventListener('click', pushAllErshoufangDetail);
            updateButtonCount('ershoufang', Object.keys(JSON.parse(GM_getValue(STORAGE_KEYS.ERSHOUFANG) || '{}')).length);
        } else if (url.includes('/ershoufang/') && !url.endsWith('.html')) {
            document.getElementById('gemini-save-ershoufang-list-btn').addEventListener('click', saveErshoufangListPage);
            document.getElementById('gemini-download-ershoufang-list-btn').addEventListener('click', () => downloadData('ershoufang-list'));
            document.getElementById('gemini-clear-ershoufang-list-btn').addEventListener('click', () => clearData('ershoufang-list'));
            document.getElementById('gemini-push-ershoufang-list-btn').addEventListener('click', pushAllErshoufangList);
            updateButtonCount('ershoufang-list', Object.keys(JSON.parse(GM_getValue(STORAGE_KEYS.ERSHOUFANG_LIST) || '{}')).length);
        } else if (url.includes('/chengjiao/')) {
            document.getElementById('gemini-download-chengjiao-btn').addEventListener('click', () => downloadData('chengjiao'));
            document.getElementById('gemini-clear-chengjiao-btn').addEventListener('click', () => clearData('chengjiao'));
            updateButtonCount('chengjiao', Object.keys(JSON.parse(GM_getValue(STORAGE_KEYS.CHENGJIAO) || '{}')).length);
        }

        GM_addStyle(`
            #gemini-chengjiao-panel, #gemini-ershoufang-panel, #gemini-ershoufang-list-panel { display: flex; align-items: center; position: fixed; right: 20px; bottom: 20px; z-index: 9999; }
            .gemini-main-btn, .gemini-clear-btn, .gemini-save-btn, .gemini-push-btn {
                border: none; border-radius: 8px; cursor: pointer;
                box-shadow: 0 4px 12px rgba(0,0,0,0.15); font-size: 14px;
                display: flex; align-items: center; justify-content: center;
                transition: all 0.2s ease; margin-left: 10px; height: 40px; color: white; padding: 0 15px;
            }
            .gemini-main-btn { background-color: #00AE66; }
            .gemini-main-btn:hover { background-color: #00995a; }
            .gemini-clear-btn { background-color: #F56C6C; width: 50px; }
            .gemini-clear-btn:hover { background-color: #d32f2f; }
            .gemini-save-btn { background-color: #409EFF; font-weight: bold; }
            .gemini-save-btn:hover { background-color: #3a8ee6; }
            .gemini-push-btn { background-color: #E6A23C; font-weight: bold; }
            .gemini-push-btn:hover { background-color: #d4912f; }
            .gemini-push-btn.loading { background-color: #909399; cursor: not-allowed; }
            .gemini-data-count {
                background-color: white; color: #00AE66; padding: 2px 6px;
                border-radius: 10px; margin-left: 8px; font-weight: bold; font-size: 12px;
            }
            .gemini-config-panel {
                position: fixed; left: 20px; bottom: 20px; z-index: 9998;
                background: white; border-radius: 12px; box-shadow: 0 4px 20px rgba(0,0,0,0.15);
                padding: 15px; width: 320px; display: none;
            }
            .gemini-config-panel.show { display: block; }
            .gemini-config-header {
                display: flex; justify-content: space-between; align-items: center;
                margin-bottom: 12px; padding-bottom: 8px; border-bottom: 1px solid #eee;
            }
            .gemini-config-title { font-weight: bold; font-size: 14px; color: #333; }
            .gemini-config-close { cursor: pointer; color: #999; font-size: 16px; }
            .gemini-config-close:hover { color: #666; }
            .gemini-config-row { margin-bottom: 12px; }
            .gemini-config-label { display: block; font-size: 12px; color: #666; margin-bottom: 4px; }
            .gemini-config-input {
                width: 100%; padding: 8px 12px; border: 1px solid #ddd;
                border-radius: 6px; font-size: 13px; box-sizing: border-box;
            }
            .gemini-config-input:focus { outline: none; border-color: #409EFF; }
            .gemini-config-actions { display: flex; gap: 8px; margin-top: 15px; }
            .gemini-config-btn {
                flex: 1; padding: 8px; border: none; border-radius: 6px;
                font-size: 13px; cursor: pointer; transition: background-color 0.2s;
            }
            .gemini-config-btn.save { background-color: #409EFF; color: white; }
            .gemini-config-btn.save:hover { background-color: #3a8ee6; }
            .gemini-config-btn.cancel { background-color: #f5f7fa; color: #666; }
            .gemini-config-btn.cancel:hover { background-color: #e4e7ed; }
            .gemini-config-toggle {
                position: fixed; left: 20px; bottom: 20px; z-index: 9999;
                background-color: #909399; color: white; border: none;
                border-radius: 8px; padding: 8px 12px; cursor: pointer;
                font-size: 13px; box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            }
            .gemini-config-toggle:hover { background-color: #7a7d82; }
            .gemini-toast {
                position: fixed; top: 50%; left: 50%; transform: translate(-50%, -50%);
                background: rgba(0,0,0,0.8); color: white; padding: 15px 25px;
                border-radius: 8px; font-size: 14px; z-index: 99999;
                display: none; text-align: center;
            }
            .gemini-toast.show { display: block; }
            .gemini-toast.success { background: rgba(103, 194, 58, 0.9); }
            .gemini-toast.error { background: rgba(245, 108, 108, 0.9); }
        `);
    }

    function createConfigPanel() {
        const configPanel = document.createElement('div');
        configPanel.className = 'gemini-config-panel';
        configPanel.id = 'gemini-config-panel';

        const config = getPushConfig();

        configPanel.innerHTML = `
            <div class="gemini-config-header">
                <span class="gemini-config-title">推送配置</span>
                <span class="gemini-config-close" id="gemini-config-close">×</span>
            </div>
            <div class="gemini-config-row">
                <label class="gemini-config-label">推送地址</label>
                <input type="text" class="gemini-config-input" id="gemini-push-url" value="${config.pushUrl || ''}" placeholder="如: http://localhost:8000/api/v1/push">
            </div>
            <div class="gemini-config-row">
                <label class="gemini-config-label">API Key</label>
                <input type="text" class="gemini-config-input" id="gemini-api-key" value="${config.apiKey || ''}" placeholder="如: profo_xxxxxxxxxxxxx">
            </div>
            <div class="gemini-config-actions">
                <button class="gemini-config-btn cancel" id="gemini-config-cancel">取消</button>
                <button class="gemini-config-btn save" id="gemini-config-save">保存配置</button>
            </div>
        `;

        const toggleBtn = document.createElement('button');
        toggleBtn.className = 'gemini-config-toggle';
        toggleBtn.id = 'gemini-config-toggle';
        toggleBtn.innerText = '⚙️ 配置';

        const toast = document.createElement('div');
        toast.className = 'gemini-toast';
        toast.id = 'gemini-toast';

        document.body.appendChild(configPanel);
        document.body.appendChild(toggleBtn);
        document.body.appendChild(toast);

        toggleBtn.addEventListener('click', () => {
            configPanel.classList.toggle('show');
            if (configPanel.classList.contains('show')) {
                toggleBtn.style.display = 'none';
            }
        });

        document.getElementById('gemini-config-close').addEventListener('click', () => {
            configPanel.classList.remove('show');
            toggleBtn.style.display = 'block';
        });

        document.getElementById('gemini-config-cancel').addEventListener('click', () => {
            configPanel.classList.remove('show');
            toggleBtn.style.display = 'block';
        });

        document.getElementById('gemini-config-save').addEventListener('click', () => {
            const pushUrl = document.getElementById('gemini-push-url').value.trim();
            const apiKey = document.getElementById('gemini-api-key').value.trim();

            if (!pushUrl) {
                showToast('请填写推送地址', 'error');
                return;
            }

            if (!apiKey) {
                showToast('请填写API Key', 'error');
                return;
            }

            savePushConfig({ pushUrl, apiKey });
            showToast('配置保存成功', 'success');

            setTimeout(() => {
                configPanel.classList.remove('show');
                toggleBtn.style.display = 'block';
            }, 1000);
        });
    }

    function getPushConfig() {
        const config = GM_getValue(STORAGE_KEYS.PUSH_CONFIG);
        return config ? JSON.parse(config) : { pushUrl: '', apiKey: '' };
    }

    function savePushConfig(config) {
        GM_setValue(STORAGE_KEYS.PUSH_CONFIG, JSON.stringify(config));
    }

    function showToast(message, type = 'success') {
        const toast = document.getElementById('gemini-toast');
        toast.innerText = message;
        toast.className = `gemini-toast show ${type}`;

        setTimeout(() => {
            toast.classList.remove('show');
        }, 2500);
    }

    function pushAllErshoufangDetail() {
        const config = getPushConfig();
        if (!config.pushUrl || !config.apiKey) {
            showToast('请先配置推送地址和API Key', 'error');
            document.getElementById('gemini-config-panel').classList.add('show');
            document.getElementById('gemini-config-toggle').style.display = 'none';
            return;
        }

        const button = document.getElementById('gemini-push-ershoufang-btn');
        button.innerText = '推送中...';
        button.classList.add('loading');

        const data = GM_getValue(STORAGE_KEYS.ERSHOUFANG);
        if (!data || data === '{}') {
            showToast('暂无保存的房源数据，请先点击"一键保存本页信息"', 'error');
            button.innerText = '推送房源';
            button.classList.remove('loading');
            return;
        }

        const houseList = Object.values(JSON.parse(data));
        if (houseList.length === 0) {
            showToast('暂无保存的房源数据', 'error');
            button.innerText = '推送房源';
            button.classList.remove('loading');
            return;
        }

        const pushData = houseList.map(convertDetailToPushFormat);
        log(`推送在售详情房源: ${pushData.length} 条`);

        GM_xmlhttpRequest({
            method: 'POST',
            url: config.pushUrl,
            headers: {
                'X-API-Key': config.apiKey,
                'Content-Type': 'application/json'
            },
            data: JSON.stringify(pushData),
            timeout: 60000,
            onload: function(response) {
                try {
                    const result = JSON.parse(response.responseText);
                    if (response.status === 200) {
                        if (result.success > 0) {
                            showToast(`推送成功！成功: ${result.success}, 失败: ${result.failed}`, 'success');
                        } else {
                            const errorMsg = result.errors && result.errors[0] ? result.errors[0].reason : '推送失败';
                            showToast(`推送失败: ${errorMsg}`, 'error');
                        }
                    } else {
                        const errorMsg = result.detail || result.message || `HTTP ${response.status}`;
                        showToast(`推送失败: ${errorMsg}`, 'error');
                        logError('推送失败响应:', response.status, response.responseText);
                    }
                } catch (parseError) {
                    showToast(`响应解析错误: ${response.responseText?.substring(0, 100)}`, 'error');
                    logError('响应解析错误:', parseError, response.responseText);
                } finally {
                    button.innerText = '推送房源';
                    button.classList.remove('loading');
                }
            },
            onerror: function(error) {
                showToast(`网络错误: ${error.message || '请求失败'}`, 'error');
                logError('推送网络错误:', error);
                button.innerText = '推送房源';
                button.classList.remove('loading');
            },
            ontimeout: function() {
                showToast('请求超时，请检查后端服务是否运行', 'error');
                logError('推送超时');
                button.innerText = '推送房源';
                button.classList.remove('loading');
            }
        });
    }

    function pushAllErshoufangList() {
        const config = getPushConfig();
        if (!config.pushUrl || !config.apiKey) {
            showToast('请先配置推送地址和API Key', 'error');
            document.getElementById('gemini-config-panel').classList.add('show');
            document.getElementById('gemini-config-toggle').style.display = 'none';
            return;
        }

        const button = document.getElementById('gemini-push-ershoufang-list-btn');
        button.innerText = '推送中...';
        button.classList.add('loading');

        const data = GM_getValue(STORAGE_KEYS.ERSHOUFANG_LIST);
        if (!data || data === '{}') {
            showToast('暂无保存的房源数据', 'error');
            button.innerText = '推送全部';
            button.classList.remove('loading');
            return;
        }

        const houseList = Object.values(JSON.parse(data));
        if (houseList.length === 0) {
            showToast('暂无保存的房源数据', 'error');
            button.innerText = '推送全部';
            button.classList.remove('loading');
            return;
        }

        const pushData = houseList.map(convertToPushFormat);
        log(`批量推送 ${pushData.length} 条房源数据`);

        GM_xmlhttpRequest({
            method: 'POST',
            url: config.pushUrl,
            headers: {
                'X-API-Key': config.apiKey,
                'Content-Type': 'application/json'
            },
            data: JSON.stringify(pushData),
            timeout: 60000,
            onload: function(response) {
                try {
                    const result = JSON.parse(response.responseText);
                    if (response.status === 200) {
                        if (result.success > 0) {
                            showToast(`批量推送成功！成功: ${result.success}, 失败: ${result.failed}`, 'success');
                        } else {
                            const errorMsg = result.errors && result.errors[0] ? result.errors[0].reason : '推送失败';
                            showToast(`推送失败: ${errorMsg}`, 'error');
                        }
                    } else {
                        const errorMsg = result.detail || result.message || `HTTP ${response.status}`;
                        showToast(`推送失败: ${errorMsg}`, 'error');
                        logError('批量推送失败响应:', response.status, response.responseText);
                    }
                } catch (parseError) {
                    showToast(`响应解析错误: ${response.responseText?.substring(0, 100)}`, 'error');
                    logError('批量推送响应解析错误:', parseError, response.responseText);
                } finally {
                    button.innerText = '推送全部';
                    button.classList.remove('loading');
                }
            },
            onerror: function(error) {
                showToast(`网络错误: ${error.message || '请求失败'}`, 'error');
                logError('批量推送网络错误:', error);
                button.innerText = '推送全部';
                button.classList.remove('loading');
            },
            ontimeout: function() {
                showToast('请求超时，请检查后端服务是否运行', 'error');
                logError('批量推送超时');
                button.innerText = '推送全部';
                button.classList.remove('loading');
            }
        });
    }

    function extractCurrentHouseData() {
        const getText = (selector) => {
            try {
                return document.querySelector(selector)?.innerText.trim() || '';
            } catch (e) {
                logWarn(`选择器 ${selector} 获取失败:`, e.message);
                return '';
            }
        };
        const getFromInfoList = (label) => {
            try {
                const allLi = document.querySelectorAll('.base .content li, .transaction .content li');
                for (const li of allLi) {
                    if (li.querySelector('.label')?.innerText === label) {
                        const clone = li.cloneNode(true);
                        clone.querySelector('.label')?.remove();
                        return clone.innerText.trim();
                    }
                }
                return '';
            } catch (e) {
                logWarn(`获取 ${label} 失败:`, e.message);
                return '';
            }
        };

        const title = getText('h1.main');
        const community = getText('.communityName > a.info') || getText('.communityName a.info');
        const totalPrice = getText('.price .total');
        const layout = getFromInfoList('房屋户型');
        const floor = getFromInfoList('所在楼层');
        const grossArea = getFromInfoList('建筑面积');
        const innerArea = getFromInfoList('套内面积');
        const direction = getFromInfoList('房屋朝向');
        const decoration = getFromInfoList('装修情况');
        const structure = getFromInfoList('户型结构');
        const buildingType = getFromInfoList('建筑类型');
        const elevatorRatio = getFromInfoList('梯户比例');
        const listDate = getFromInfoList('挂牌时间');
        const ownership = getFromInfoList('交易权属');
        const ownershipYears = getFromInfoList('房屋年限');
        const propertyRight = getFromInfoList('产权所属');
        const lastTrade = getFromInfoList('上次交易');
        const heating = getFromInfoList('供暖方式');
        const mortgage = getFromInfoList('抵押信息');
        const yearAndBuildType = getText('.houseInfo .area .subInfo');
        const fullArea = getText('.areaName > .info') || getText('.areaName .info');

        if (!title || !community) {
            logWarn('缺少必要字段: title=%s, community=%s', title, community);
            return null;
        }

        const areaParts = fullArea.split(/\s+/).filter(Boolean);

        let buildYear = null;
        if (yearAndBuildType) {
            const yearMatch = yearAndBuildType.match(/(\d{4})年建/);
            if (yearMatch) {
                buildYear = parseInt(yearMatch[1]);
            }
        }

        const layoutInfo = parseLayoutString(layout);

        const cleanFloor = floor ? floor.split('咨询楼层')[0].trim() : '';

        const areaValue = safeParseFloat(grossArea);
        const validArea = !isNaN(areaValue) && areaValue > 0 ? areaValue : 0.01;

        const priceValue = safeParseFloat(totalPrice);
        const validPrice = !isNaN(priceValue) && priceValue > 0 ? priceValue : 0.01;

        const validListDate = normalizeDate(listDate);

        const floorPlanImages = scrapeFloorPlanImages();
        const allPropertyImages = scrapeAllPropertyImages();
        const combinedImages = [...new Set([...floorPlanImages, ...allPropertyImages])];

        let hasElevator = null;
        if (elevatorRatio) {
            const elevatorMatch = elevatorRatio.match(/(\d+)梯/);
            if (elevatorMatch && parseInt(elevatorMatch[1]) > 0) {
                hasElevator = true;
            }
        }

        let ownershipYearsNum = null;
        if (ownershipYears) {
            const yearsMatch = ownershipYears.match(/(\d+)/);
            if (yearsMatch) {
                ownershipYearsNum = parseInt(yearsMatch[1]);
            }
        }

        const cleanMortgage = mortgage ? mortgage.replace(/\s*查看详情\s*/g, '').trim() : '';

        return {
            '数据源': '贝壳',
            '房源ID': window.location.href,
            '状态': '在售',
            '小区名': community || '未知小区',
            '室': layoutInfo.rooms,
            '厅': layoutInfo.halls,
            '卫': layoutInfo.baths,
            '朝向': direction || '未知',
            '楼层': cleanFloor || '未知楼层',
            '面积': validArea,
            '套内面积': !isNaN(safeParseFloat(innerArea)) && safeParseFloat(innerArea) > 0 ? safeParseFloat(innerArea) : null,
            '挂牌价': validPrice,
            '上架时间': validListDate,
            '物业类型': buildingType || null,
            '建筑年代': buildYear,
            '建筑结构': structure || null,
            '装修情况': decoration || null,
            '电梯': hasElevator,
            '产权性质': ownership || null,
            '产权年限': ownershipYearsNum,
            '上次交易': lastTrade || null,
            '供暖方式': heating || null,
            '房源描述': null,
            '图片链接': combinedImages.length > 0 ? combinedImages : null,
            '行政区': areaParts[0] || '',
            '商圈': areaParts[1] || ''
        };
    }

    function convertDetailToPushFormat(house) {
        const layoutInfo = parseLayoutString(house['户型']);

        const areaValue = typeof house['建筑面积(㎡)'] === 'number' ? house['建筑面积(㎡)'] : 0;
        const validArea = !isNaN(areaValue) && areaValue > 0 ? areaValue : 0.01;

        const innerAreaValue = typeof house['套内面积(㎡)'] === 'number' ? house['套内面积(㎡)'] : 0;
        const validInnerArea = !isNaN(innerAreaValue) && innerAreaValue > 0 ? innerAreaValue : null;

        const priceValue = typeof house['总价(万)'] === 'number' ? house['总价(万)'] : 0;
        const validPrice = !isNaN(priceValue) && priceValue > 0 ? priceValue : 0.01;

        const listDate = house['挂牌时间'] || '';
        const validListDate = normalizeDate(listDate);

        const imageUrls = [];
        if (house['户型图'] && Array.isArray(house['户型图'])) {
            imageUrls.push(...house['户型图']);
        }
        if (house['图片链接'] && Array.isArray(house['图片链接'])) {
            imageUrls.push(...house['图片链接']);
        }
        const uniqueImages = [...new Set(imageUrls)];

        let hasElevator = null;
        if (house['梯户比例']) {
            const elevatorMatch = house['梯户比例'].match(/(\d+)梯/);
            if (elevatorMatch && parseInt(elevatorMatch[1]) > 0) {
                hasElevator = true;
            }
        }

        let ownershipYearsNum = null;
        if (house['房屋年限']) {
            const yearsMatch = house['房屋年限'].match(/(\d+)/);
            if (yearsMatch) {
                ownershipYearsNum = parseInt(yearsMatch[1]);
            }
        }

        return {
            '数据源': '贝壳',
            '房源ID': house['详情链接'] || '',
            '状态': '在售',
            '小区名': house['小区'] || '未知小区',
            '室': layoutInfo.rooms,
            '厅': layoutInfo.halls,
            '卫': layoutInfo.baths,
            '朝向': house['朝向'] || '未知',
            '楼层': house['楼层'] || '未知楼层',
            '面积': validArea,
            '套内面积': validInnerArea,
            '挂牌价': validPrice,
            '上架时间': validListDate,
            '物业类型': house['建筑类型'] || null,
            '建筑年代': typeof house['年代'] === 'number' ? house['年代'] : null,
            '建筑结构': house['户型结构'] || null,
            '装修情况': house['装修'] || null,
            '电梯': hasElevator,
            '产权性质': house['交易权属'] || null,
            '产权年限': ownershipYearsNum,
            '上次交易': house['上次交易'] || null,
            '供暖方式': house['供暖方式'] || null,
            '房源描述': null,
            '图片链接': uniqueImages.length > 0 ? uniqueImages : null,
            '行政区': house['区域'] && house['区域'] !== 'N/A' ? house['区域'] : '',
            '商圈': house['商圈'] && house['商圈'] !== 'N/A' ? house['商圈'] : ''
        };
    }

    function convertToPushFormat(house) {
        const layoutInfo = parseLayoutString(house['户型']);

        const areaValue = typeof house['建筑面积(㎡)'] === 'number' ? house['建筑面积(㎡)'] : 0;
        const validArea = !isNaN(areaValue) && areaValue > 0 ? areaValue : 0.01;

        const priceValue = typeof house['总价(万)'] === 'number' ? house['总价(万)'] : 0;
        const validPrice = !isNaN(priceValue) && priceValue > 0 ? priceValue : 0.01;

        const listDate = house['发布时间'] || house['挂牌时间'] || '';
        const validListDate = normalizeDate(listDate);

        const imageUrls = [];
        if (house['户型图'] && Array.isArray(house['户型图'])) {
            imageUrls.push(...house['户型图']);
        }
        if (house['图片链接'] && Array.isArray(house['图片链接'])) {
            imageUrls.push(...house['图片链接']);
        }
        const uniqueImages = [...new Set(imageUrls)];

        return {
            '数据源': '贝壳',
            '房源ID': house['详情链接'] || '',
            '状态': '在售',
            '小区名': house['小区'] || '未知小区',
            '室': layoutInfo.rooms,
            '厅': layoutInfo.halls,
            '卫': layoutInfo.baths,
            '朝向': house['朝向'] || '未知',
            '楼层': house['楼层'] || '未知楼层',
            '面积': validArea,
            '挂牌价': validPrice,
            '上架时间': validListDate,
            '建筑年代': typeof house['年代'] === 'number' ? house['年代'] : null,
            '装修情况': house['装修'] || null,
            '行政区': house['区域'] || '',
            '商圈': house['商圈'] || '',
            '图片链接': uniqueImages.length > 0 ? uniqueImages : null
        };
    }

    function normalizeDate(dateStr) {
        if (!dateStr || dateStr.trim() === '') {
            return new Date().toISOString().split('T')[0];
        }

        const isoDateMatch = dateStr.match(/(\d{4})[-/](\d{1,2})[-/](\d{1,2})/);
        if (isoDateMatch) {
            const year = parseInt(isoDateMatch[1]);
            const month = parseInt(isoDateMatch[2]).toString().padStart(2, '0');
            const day = parseInt(isoDateMatch[3]).toString().padStart(2, '0');
            return `${year}-${month}-${day}`;
        }

        const monthAgoMatch = dateStr.match(/(\d+)\s*月\s*前/);
        if (monthAgoMatch) {
            const monthsAgo = parseInt(monthAgoMatch[1]);
            const date = new Date();
            date.setMonth(date.getMonth() - monthsAgo);
            return date.toISOString().split('T')[0];
        }

        const dayAgoMatch = dateStr.match(/(\d+)\s*天\s*前/);
        if (dayAgoMatch) {
            const daysAgo = parseInt(dayAgoMatch[1]);
            const date = new Date();
            date.setDate(date.getDate() - daysAgo);
            return date.toISOString().split('T')[0];
        }

        const weekAgoMatch = dateStr.match(/(\d+)\s*周\s*前/);
        if (weekAgoMatch) {
            const weeksAgo = parseInt(weekAgoMatch[1]);
            const date = new Date();
            date.setDate(date.getDate() - weeksAgo * 7);
            return date.toISOString().split('T')[0];
        }

        const yearMonthMatch = dateStr.match(/(\d{4})年(\d{1,2})月/);
        if (yearMonthMatch) {
            const year = parseInt(yearMonthMatch[1]);
            const month = parseInt(yearMonthMatch[2]).toString().padStart(2, '0');
            return `${year}-${month}-01`;
        }

        logWarn('无法解析日期:', dateStr);
        return new Date().toISOString().split('T')[0];
    }

    function updateButtonCount(type, count) {
        const countElement = document.getElementById(`gemini-${type}-count`);
        if (countElement) countElement.innerText = count;
    }

    function getAreaName() {
        const url = window.location.href;
        let areaName = '未知区域';
        if (url.includes('/chengjiao/')) {
            areaName = document.querySelector('div.deal-bread a:nth-last-child(2)')?.innerText.replace('二手房成交', '') || '成交房源';
        } else if (url.includes('/ershoufang/') && url.endsWith('.html')) {
            const areaElements = document.querySelectorAll('.areaName .info a');
            if (areaElements.length > 1) {
                areaName = areaElements[areaElements.length - 1].innerText;
            } else if (areaElements.length === 1) {
                areaName = areaElements[0].innerText;
            }
        } else if (url.includes('/ershoufang/') && !url.endsWith('.html')) {
            const selectedArea = document.querySelector('.m-filter .position a.selected');
            if (selectedArea && selectedArea.innerText !== '区域') {
                areaName = selectedArea.innerText;
            } else {
                const pathMatch = url.match(/\/ershoufang\/([^\/]+)\//);
                if (pathMatch) {
                    areaName = pathMatch[1];
                }
            }
        }
        return areaName;
    }

    function downloadData(type) {
        let storageKey, typeName;
        if (type === 'chengjiao') {
            storageKey = STORAGE_KEYS.CHENGJIAO;
            typeName = '成交房源';
        } else if (type === 'ershoufang') {
            storageKey = STORAGE_KEYS.ERSHOUFANG;
            typeName = '在售详情房源';
        } else if (type === 'ershoufang-list') {
            storageKey = STORAGE_KEYS.ERSHOUFANG_LIST;
            typeName = '在售列表房源';
        }

        const date = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        const areaName = getAreaName();
        const fileName = `${date}_${areaName}_${typeName}.csv`;

        const rawData = GM_getValue(storageKey);
        if (!rawData || rawData === '{}') {
            alert(`尚未收集到任何"${typeName}"信息！`);
            return;
        }
        const data = Object.values(JSON.parse(rawData));
        if (data.length === 0) {
            alert('数据为空，无法下载。');
            return;
        }

        const headers = Object.keys(data[0]);
        let csvContent = headers.join(',') + '\n';
        data.forEach(row => {
            const values = headers.map(header => {
                let value = row[header] === undefined || row[header] === null ? '' : row[header];
                if (Array.isArray(value)) {
                    value = value.join('; ');
                }
                return `"${String(value).replace(/"/g, '""')}"`;
            });
            csvContent += values.join(',') + '\n';
        });

        const blob = new Blob([`\uFEFF${csvContent}`], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = fileName;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    }

    function clearData(type) {
        let storageKey, typeName;
        if (type === 'chengjiao') {
            storageKey = STORAGE_KEYS.CHENGJIAO;
            typeName = '成交';
        } else if (type === 'ershoufang') {
            storageKey = STORAGE_KEYS.ERSHOUFANG;
            typeName = '在售详情';
        } else if (type === 'ershoufang-list') {
            storageKey = STORAGE_KEYS.ERSHOUFANG_LIST;
            typeName = '在售列表';
        }
        if (confirm(`您确定要清空所有已收集的"${typeName}"房源信息吗？此操作不可撤销。`)) {
            GM_setValue(storageKey, '{}');
            updateButtonCount(type, 0);
            alert(`"${typeName}"数据已清空！`);
        }
    }

    main();
})();
