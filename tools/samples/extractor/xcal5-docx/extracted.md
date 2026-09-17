<!-- block-0001 -->
파란색과 하늘색의 선형 패턴으로, 상하로 흐르는 파형과 같은 구조를 보여줍니다. 배경은 흰색으로, 파스텔 톤의 파란색과 하늘색의 조화가 돋보입니다. 선들은 부드럽게 곧어져 있으며, 하단에는 청색과 하늘색의 조화가



<!-- block-0004 -->
OPTis

<!-- block-0002 -->
## Common 사용설명서

<!-- block-0003 -->
Doc Rev: 04 Product Version: 3.20 2012. 09



<!-- block-0005 -->
© 2022 Innowireless Co., Ltd., All rights reserved. This User Guide provides an overall information for the tool. This shall not be changed, distributed to the public, and opened to the third person without written permission. Accuver is not responsible for any direct or indirect damages arisen or related to use of this manual. All information included herein may be changed without prior notice.

<!-- block-0006 -->
Please read and follow the instructions below before attempting to install and to operate this product. Contact Innowireless Co., Ltd. if you need help with this product.

<!-- block-0007 -->
Accuver Co., Ltd., Address: Innowireless B/D,190 Seohyeon-ro, Bundang-Gu, Seongnam-Si, Kyungki-Do, Korea Web site: www.Accuver.com Phone #: +82-31-788-1700 Fax #: +82-31-705-1246



<!-- block-0008 -->
R evision History



<!-- block-0011 -->
| Rev# | Version | Date | Details |
|---|---|---|---|
| 0 | 5.0.0.0 | 2020 April | XCAL5 Initial version |
| 1 | 5.* | 2020 Nov | Highlighted in Yellow color |
| 2 | 5.* | 2021 Mar | Addition of Integrated Execution GUI |
| 3 | 5.* | 2022 Jul | Change GUI, Autocall Additional option. |
| 4 | 5.* | 2023 Sep | Autocall Additional option. |
| 5 | 5.* | 2024 Mar | Start condition, Autocall Additional setting MOS |
| 6 | 5. | 2024 Jun | BTS display range, Support Chipset original format |
| 7 | 5. | 2024 Sep | Tools(Integrated converter, convert to PCAP etc.), Group & Multi call, TMS Map, Google & Google Static Map |



<!-- block-0015 -->
Revision History.............................................................................................................II Contents..........................................................................................................................I Overview.........................................................................................................................1 Special Features...........................................................................................................2 System Requirements...................................................................................................4 Getting Started...............................................................................................................5 Product Components.....................................................................................................6 Configuring Windows OS................................................................................................6 Installing Software (with Setup Package).........................................................................7 Installing Software (with Patch Files)..............................................................................8 Connecting Test UEs to XCAL.........................................................................................8 Executing XCAL Program...............................................................................................9 Running Software.......................................................................................................10 Multi product running..................................................................................................11 Main Menu.....................................................................................................................14 Graphic User Interface.................................................................................................15 Menu Bar...................................................................................................................17 File......................................................................................................................17 Setting.................................................................................................................53 Statistics/Status....................................................................................................90 User Defined.......................................................................................................113 Call Statistics......................................................................................................117 Mobile Reset.......................................................................................................124 Window..............................................................................................................124 Help...................................................................................................................124 Icon Bar...................................................................................................................125 Tree menu...............................................................................................................127 Tree Composition................................................................................................127 Device List..........................................................................................................128



<!-- block-0020 -->
GPS...................................................................................................................130 Supported KPIs...................................................................................................130 Search Keyword..................................................................................................130 Message.............................................................................................................130 Layer3 KPI..........................................................................................................139 XCAL-Smart........................................................................................................141 Autocall KPI........................................................................................................143 Status Bar................................................................................................................154 Port Setting.................................................................................................................156 Auto Port setting.......................................................................................................156 Configuring Mobile port manually (In Mobile Alias Setting window)..................................157 Configuring Mobile port manually (In Port Setting window).............................................159 Starting/Stopping Logging..........................................................................................162 Manual Logging.........................................................................................................162 Autocall Logging.......................................................................................................163 Configuring AutoCall Sceanrio (By Call Type)..........................................................163 Configuring Multisession Scenario…………………………………………………………………………………….168 Configuring Multi RAB Scenario…………………………………………………………………………………………170 Configuring Group Call Scenario……………………………………………………………………………………….172 Configuring Multi Call Scenario…………………………………………………………………………………………174 Configuring AutoCall Common Options...................................................................176 Configuring Call Scheduler....................................................................................177 Starting AutoCall Test..........................................................................................180 Stopping AutoCall Test.........................................................................................181 Real-Time Mapping.....................................................................................................182 Connecting a GPS Receiver.........................................................................................182 Using GPS Data in Test UE....................................................................................182 Using GPS Data in Scanner...................................................................................183 Using USB GPS....................................................................................................183 Opening Map Files.....................................................................................................184 Smart Map..........................................................................................................185 MapXtreme.........................................................................................................186 TMS...................................................................................................................188 Google Static Map................................................................................................190 Google Map.........................................................................................................191 Image File..........................................................................................................192 Starting Real Time Mapping Window............................................................................193 Monitoring Parameters in Map...............................................................................193 Tracing Test Route in the Past in Map.....................................................................194



<!-- block-0025 -->
Displaying BTS / Repeater / Serving Line / Coverage...............................................195



<!-- block-0029 -->
XCAL is a real-time software solution for wireless network optimization and performance measurement. It interfaces test UEs such as mobile phones, modems, network cards, and scanners to collect data and to perform QoS tests.

<!-- block-0030 -->
XCAL collects Layer 1, 2, 3 messages and TCP/IP packets from both the air and data interface of all commercially available technologies [CDMA IS95A/B, 1XRTT, EVDO (Rev. 0, Rev. A, and Rev. B), GSM, GPRS, EDGE, UMTS, HSDPA, HSUPA, HSPA+, DC-HSDPA, WiMAX, LTE, LTE-CA, and 5G NR].

<!-- block-0031 -->
It also performs various QoS test for Voice and Data service based on the embedded automated call scripts. XCAL integrated RF air interface information along with QoS test result in a same platform for overall performance analysis. XCAL has also been proven as a great solution in the world to significantly reduce overhead and improve operational efficiency.

<!-- block-0032 -->
XCAL is basically developed for a single PC (laptop) solution, but it could be extended to mass call test solution with additional hardware to run quite a lot of terminals in parallel for benchmarking test and capacity test.



<!-- block-0033 -->
디버그 도구의 'Enclave List' 창을 보여주며, Module 1.0.94-AAAA(171)과 Module 2가 표시되어 있습니다. Scanner 4가 'SCanA/Bs'로 표시되며, PCCall과 ISUInfo가 오렌지색으로 나타납니다. 중앙에는 'Replayed Message Window'가 열려 있으며, '



<!-- sec-0011 block-0038 -->
## XCAL Program Overview

<!-- block-0039 -->
### Special Features

<!-- block-0040 -->
XCAL is provided with the following highlighted features:



<!-- sec-0012 block-0041 -->
## Simple, Easy, Intuitive Graphic Interface

<!-- block-0042 -->
• To provide intuitive and user-friendly user interface.

<!-- block-0043 -->
• To provide useful and multiple icons and mouse menus.

<!-- block-0044 -->
• To provide simple and easy configurations for installations and call tests.

<!-- block-0045 -->
• To visualize all call tests related status, real-time monitoring data, and statistics.



<!-- sec-0013 block-0046 -->
## Log and Decode Data in Real-time

<!-- block-0047 -->
• To log and decode data in real-time.



<!-- sec-0014 block-0048 -->
## Automatic Call Generation and Termination

<!-- block-0049 -->
• To create AutoCall scenarios by call types; Voice, Video, Telephony Call(WCDMA), FTP, HTTP, PPP, Ping, Iperf, TWAMP, TraceRT Call, Email, SMS/MMS, YouTube, App, etc.

<!-- block-0050 -->
• To measure Layer 1,2,3 messages and TCP/IP packet message by connecting mobiles and scanners to XCAL.

<!-- block-0051 -->
• To support call tests up to 6 mobiles simultaneously.



<!-- sec-0015 block-0052 -->
## All Commercially Available Mobile Chipsets Support

<!-- block-0053 -->
### Voice/Data Performance Test for Different Technologies/Operators

<!-- block-0054 -->
• To compare and benchmark voice and data performance for different technologies and operators.



<!-- sec-0016 block-0055 -->
## Real-Time Monitoring

<!-- block-0056 -->
• To visualize measurement data in real-time by linking GPS data.

<!-- block-0057 -->
• To monitor measurement data in real-time in various types: message, graph, table, chart, map, etc.

<!-- block-0058 -->
• To provide comprehensive graphic analysis of signal and data throughput.

<!-- block-0059 -->
• To analyze handoff.



<!-- sec-0017 block-0064 -->
## Diagnosis and Statistics

<!-- block-0065 -->
• To declare Call Events, Call Drop, Setup Fail, Low Throughput, etc.

<!-- block-0066 -->
• To provide statistical data in multiple types.

<!-- block-0067 -->
• Anritsu Scanner: 8720, 8740, 8780

<!-- block-0068 -->
• DRT Scanner: CDMA/EVDO, GSM/WCDMA, WiMAX, LTE.

<!-- block-0069 -->
• Panasonic Scanner: WCDMA

<!-- block-0070 -->
• R&S Scanner: TSMW, TSME/TSME6/TSMA/TSM6, TSMW/TSME/TSMA(NB-IoT),

<!-- block-0078 -->
TSME6/TSMA6(5GNR)

<!-- block-0071 -->
• Venture Scanner: LTE(FDD/TDD), UMTS, CDMA/EVDO, GSM, Spectrum, CW/CH Power



<!-- sec-0018 block-0072 -->
## Audible/Visible Alarms

<!-- block-0073 -->
• To provide audible and visible alarms for important call events.



<!-- sec-0019 block-0074 -->
## Log File Replay

<!-- block-0075 -->
• To replay log file.



<!-- sec-0020 block-0081 -->
## System Requirements

<!-- block-0082 -->
Before you begin, ensure that your system meets the following requirements.

<!-- block-0083 -->
| Product | Item | Requirement |
|---|---|---|
| Single,<br>MPM | CPU | Intel Core i5-7th Gen (4 cores, 2.8GHz) or newer |
|  | Monitor | 1920 * 1080(16bit) or above |
|  | RAM | 8GB(DDR4) or higher |
|  | Hard Drive | 128GB(SSD) or higher |
|  | Operation System | Windows 7 or above |
| PU12,<br>MO (PIU-S4) | CPU | Intel Core i5-7th Gen (4 cores, 2.8GHz) or newer |
|  | Monitor | 1920 * 1080(16bit) or above |
|  | RAM | 8GB(DDR4) or higher |
|  | Hard Drive | 256GB(SSD) or higher |
|  | Network | Ethernet, 1Gbps |
|  | Operation System | Windows 7 or above |
| MO3 (PIU-S6),<br>MTS | CPU | Intel Core i7-7th Gen (4 cores, 2.8GHz) or newer |
|  | Monitor | 1920 * 1080(16bit) or above |
|  | RAM | 8GB(DDR4) or higher |
|  | Hard Drive | 512GB(SSD) or higher |
|  | Network | Ethernet, 1Gbps |
|  | Operation System | Windows 10 or above |



<!-- sec-0021 -->
## System Requirements

<!-- block-0088 -->
This chapter describes what components are to be provided with the initial purchase and how to install H/W and S/W. Make sure all components are provided properly with purchase and follow the instructions for H/W and S/W installation.

<!-- block-0089 -->
© Innowireless Co., Ltd. All rights reserved.



<!-- sec-0022 block-0093 -->
## Product Components

<!-- block-0094 -->
The following components are provided upon purchase.

<!-- block-0095 -->
Software Installation CD (including User Guide) or S/W file in web link.

<!-- block-0096 -->
Key Lock Dongle (USB) or S/W license file.

<!-- block-0097 -->
Optional GPS Antenna (USB)

<!-- block-0098 -->
To activate all functions of XCAL properly, the corresponding License key must be installed. License key is provided in various types and installed in different ways depending on license key types. To be informed how to properly install your license key on your PC, contact to Accuver Sales.



<!-- sec-0023 block-0099 -->
## Configuring Windows OS

<!-- block-0100 -->
The following Windows settings are requested to ensure a correct test and get the best test result. After all required settings are done, restart system.

<!-- block-0101 -->
All applications and web browser windows should be closed before beginning installation.

<!-- block-0102 -->
| Set Item | State | Purpose |
|---|---|---|
| Firewall | Off* | To access to mobile station. |
| Windows Update | Not automatically | To maximize the performance of data call. |
| Synchronization with Internet Time | Not synchronized | To prevent a logging time from being mixed up owing to the automatic change of time by this synchronization with the time from internet server. |
| User Account Control | Off | To create a log file of call test. |
| TCP/IP setting | Detail Setting | Set Internet Protocol Version 4 (TCP/IP4) properties as<br>below:<br>IP address: 1.1.1.1<br>Subnet mask: 255.255.0.0 |



<!-- sec-0024 -->
## Configuring Windows OS

<!-- block-0107 -->
| Set Item | State | Purpose |
|---|---|---|
| Etc. |  | To maximize the performance of data call, all programs accessing to Internet network automatically such as messenger, Internet Explorer should be closed. |

<!-- block-0108 -->
When XCAL S/W is launched, the firewall is automatically set as Off. But, to check whether this automatic setting is done well, may be required according to your PC system.



<!-- sec-0025 block-0109 -->
## Installing Software (with Setup Package)

<!-- block-0110 -->
The following procedure enables you to install XCAL software on test PC appropriately. All applications should be closed on your PC before beginning installation.

<!-- block-0111 -->
Before installation of a new Setup Package, uninstall old XCAL if you have installed it already in your PC.



<!-- sec-0026 block-0112 -->
## 1. Connect USB offered.

<!-- block-0113 -->
If the installation window does not appear, find the setup.exe and run it.

<!-- block-0114 -->
In case you have a Setup S/W via a web link, download the setup.exe and run it.

<!-- block-0115 -->
2. Installation wizard will start, then read carefully and follow installation instructions properly.

<!-- block-0116 -->
• Configure a Name and Company Name.

<!-- block-0117 -->
• Assign Program Group and Program Folder.

<!-- block-0129 -->
(In default, it will use ACCUVER as program group and ‘program files/ACCUVER/XCAL’ or

<!-- block-0118 -->
‘program files(x86)/ACCUVER/XCAL’ as program folder.)

<!-- block-0119 -->
• Press Next, Update, OK, and Finish buttons.

<!-- block-0120 -->
3. The S/W will install the following S/W modules:

<!-- block-0121 -->
• XCAL main S/W application.

<!-- block-0122 -->
• Microsoft Dot Net Framework Application (Only for Windows XP).

<!-- block-0123 -->
• SmartMap Engine Application.

<!-- block-0124 -->
• WinPCAP Application.

<!-- block-0125 -->
• HHD Serial Port Monitoring Module.

<!-- block-0126 -->
• MapXtreme OEM Application.



<!-- sec-0027 -->
## 1. Connect USB offered.

<!-- block-0132 -->
• Microsoft Dot NetFrame Work Application



<!-- sec-0028 block-0133 -->
## Installing Software (with Patch Files)

<!-- block-0134 -->
Software patch files should be installed after proper software is successfully installed on PC. The following procedure enables you to install XCAL software patch file on test PC appropriately. All applications should be closed on your PC before beginning installation.

<!-- block-0135 -->
Before installation of a new software patch file, uninstall old XCAL if you have installed already in your PC.

<!-- block-0136 -->
1. Download S/W patch from web link provided by ACCUVER.

<!-- block-0137 -->
2. Run the Patch file.

<!-- block-0138 -->
3. Follow the Patch Wizard instructions.



<!-- sec-0029 block-0139 -->
## Connecting Test UEs to XCAL

<!-- block-0140 -->
XCAL allows to connect the following test UEs; Mobile Phone, Data Card, USB Modem (Dongle), Scanner, and GPS.

<!-- block-0141 -->
Appropriate driver should be installed in the test PC in advance to connect test UEs to XCAL. When test UE is physically connected to XCAL and is not recognized in Device Manager in PC, XCAL cannot recognize test UE as well.

<!-- block-0142 -->
Driver file may vary for phone models and manufacturers. Contact the provider to get a proper driver.

<!-- block-0143 -->
1. Install a proper driver.

<!-- block-0144 -->
2. Plug in test UEs to Host PC by using phone cables.

<!-- block-0145 -->
3. Check if test UEs are installed properly in Device Manager in PC.

<!-- block-0146 -->
4. If required, connect the GPS antenna to Host PC. (Optional)



<!-- sec-0030 -->
## Connecting Test UEs to XCAL

<!-- block-0153 -->
xecuting XCAL Program

<!-- block-0150 -->
The software is now successfully installed, and you’re ready to use XCAL. This chapter describes how to run the software.

<!-- block-0151 -->
© Innowireless Co., Ltd. All rights reserved.



<!-- sec-0031 block-0156 -->
## Running Software

<!-- block-0157 -->
1. Double-click XCAL icon in desktop or go to Start – Accuver – XCAL5.

<!-- block-0158 -->
2. XCAL searches for an available product to execute by checking USB dongle license key, Network License, and Multi Product.

<!-- block-0159 -->
If only one license is detected, the product will be automatically executed. If there is no license searched, all products will be displayed.

<!-- block-0160 -->
Before starting the software program when interfacing Multi-product, Hardware should be turned on with TCP/IP setting.

<!-- block-0161 -->
Please refer to the next instruction of Multi product running for more details.



<!-- sec-0032 -->
## 3. The launch screen includes License information, the saved Workspace to select, and Innowireless contact information as below.

<!-- block-0162 -->
'Accuver'의 제품을 보여주며, 'Single(XCAL-Mj)'과 'Multi(XCAL-MO)'의 모델을 포함하고 있습니다. 오른쪽에는 'SingleRCAL-MB', 'MultiRCAL-RACO', 'MultiRCAL-MTS', 'MultiRCAL-PUM', 'NURSCAL-PU17Z', 'Multi(TCAL+HUBCS Proj)'의 다양한 모

<!-- block-0163 -->
3. The launch screen includes License information, the saved Workspace to select, and Innowireless contact information as below.



<!-- block-0168 -->
'XCAL5'에 대한 라이선스 정보를 나타내며, 평가용 라이선스로, 2024년 7월 22일 10:02까지 만료되며 AMC 없음. Admin Email: won@test.com, HOST 버전: D5.0.213.N, 프로젝트 이름: default_project, 키 유형: F



<!-- sec-0034 -->
## Running Software

<!-- block-0169 -->
4. Click Start button.

<!-- block-0170 -->
5. XCAL main window appears.



<!-- block-0171 -->
YCALDER v2.0.21.3HN의 설정 화면을 보여주며, 'Mobile' 목록에 'Mobile 1 (SM-A736G)'가 선택되어 있고, 'Scanner'와 'GPS (Scanner 1)'가 선택되어 있습니다. 'Supported KPIs' 목록에는 'Message', 'Layer3 KPI', 'RF KPI', 'Qustcomm', 'SG



<!-- sec-0036 block-0172 -->
## Multi product running

<!-- block-0173 -->
1. screen appears, and Hardware is to be connected.



<!-- block-0178 -->
'XCAL'의 Accuver 사이트에서 'MCU1 - EEPROM Data Request...'라는 메시지가 표시되며, 'Retry'와 'Cancel' 버튼이 있습니다. 배경은 파란색으로, 세계 지도와 지구儀이 그려져 있으며, 'Winpcap Loading...'라는 문구가 하단에 있습니다.



<!-- sec-0038 -->
## Multi product running

<!-- block-0179 -->
When the connection to MCU is failed, [Connect Fail] alarm screen appears. Make sure LED for LAN port (L1, L2) is lighted on the hardware and retry to configure TCP/IP setting in the host PC.

<!-- block-0180 -->
2. The launch screen includes License information, the saved Workspace to select, and Innowireless contact information as below.



<!-- block-0181 -->
Accuver의 XCAL5 제품의 평가 라이선 정보를 나타내며, 평가 라이선의 만료일은 2024년 7월 22일 10:02이며 AMC 만료일은 없습니다. Admin Email은 won@test.com, HOST 버전은 D5.0.21.3N, 프로젝트 이름은 default_project,



<!-- sec-0040 -->
## Multi product running

<!-- block-0182 -->
3. Click Start.

<!-- block-0183 -->
4.



<!-- block-0188 -->
XCAL5 is displayed on the screen with a blue background featuring a globe and the text "Accuver." The screen shows a table with five slots (Slot1 to Slot5), where Slot1 is turneded on and the others are off. The elapsed time is 07, and there are buttons labeled "Select All," "Elapse - 07," and "OK." The screen is initializing route types with the text "Initializing Route Types..." at the



<!-- sec-0042 -->
## Multi product running

<!-- block-0189 -->
The number of PIU slots may differ depending on XCAL product type like MO2 hardware has 5 PIU slots as seen in above image.



<!-- sec-0043 block-0190 -->
## 5. Slot Update starts.

<!-- block-0191 -->
XCAL5 Searching with slots 1 to 5 updating, except slot 3 connecting. Elapsed -01:09, Cancel button visible. Connected Tunnel... Accuver © 2019 ALL RIGHTS RESERVED.



<!-- sec-0044 block-0192 -->
## 6. XCAL main window appears.

<!-- block-0193 -->
GUI can be different depending upon the product type.



<!-- block-0198 -->
'ACHAL.0.TOS:0.222:FW' 설정 화면을 보여주며, 플랫 스테이션(NMCU:1)에 대한 정보를 나타내고 있다. 'Module List'에서 'Module 1 (F1.0.9, 1.3)'가 선택되어 있으며, 'Stale (1.1, 9.1, F1)'이라는



<!-- sec-0046 -->
## 6. XCAL main window appears.

<!-- block-0203 -->
XCAL is provided with user-friendly and intuitive graphic user interfaces. This chapter introduces how to use basic user interface of XCAL.

<!-- block-0204 -->
This chapter introduces the graphic user interface of XCAL.

<!-- block-0205 -->
© Innowireless Co., Ltd. All rights reserved.



<!-- sec-0047 block-0209 -->
## Graphic User Interface

<!-- block-0210 -->
XCAL user interface is composed of main Menu bar at the top, Icon bar for easier approach to the frequently used functions, Dashboard, Workspace to display the setting and data monitoring windows, and Status bar to monitor the status of test UE, GPS etc.



<!-- block-0211 -->
'NETMIX' 프로젝트의 UI 화면을 보여주며, 'WORKSPACE'와 'DASHBOARD'가 빨간색으로 강조되어 있습니다. 'WORKSPACE'는 중앙에 위치하고, 'DASHBOARD'는 하단에 위치해 있습니다. 'WORKSPACE' 내부에는 'Module' 목록이 보이며, 'Module 0 (GSM:48448



<!-- sec-0049 -->
## Graphic User Interface

<!-- block-0212 -->
| tem | Description |
|---|---|
| Menu Bar | The Main Menu bar at the top includes the pull-down menus: File, Setting, Statistics/Status, User Defined, Call Statistics, Mobile Reset, Window, Help, and technology menus.<br>Technology menus vary depending on the supported technologies. For details, refer to the separately provided Features Guide for each technology. |
| Icon Bar | Icon bar approaches to the frequently used functions by simply clicking an icon. |
| Dashboard | The dashboard on the left offers Device List, Supported KPIs, and Favorite part for more easier search for the information that user wants.<br>It can be shown/hidden via  button. |



<!-- sec-0050 -->
## Graphic User Interface

<!-- block-0217 -->
Description tem It can be shown/hidden via button. Workspace A space at the center to display the selected setting and data monitoring windows. Worksheet The worksheet is at the top left under the Icon bar to save the organized windows and settings per worksheet. Right-click to create a new worksheet or edit or remove or rename the worksheet. Status Bar Status bar at the bottom shows the status of COM port synced to test UE, baud rate, MIN number, GPS connection, logging, and so on. Push pin The window can be moved out of XCAL by clicking the push pin on top of each window.



<!-- sec-0051 block-0222 -->
## Menu Bar

<!-- block-0223 -->
The Main Menu bar at the top includes eight pull-down menus namely File, Setting, Statistics/ Status, User Defined, Call Statistics, Mobile Reset, Window, Help.

<!-- block-0224 -->
Technology menus vary depending on the supported technologies. For details, refer to the separately provided Features Guide for each technology.



<!-- sec-0052 block-0225 -->
## File

<!-- block-0226 -->
File menu includes Logging On/Off, AutoCall Start/Stop, Real Time Mapping, Export Log File etc.

<!-- block-0227 -->
Menu Description Logging On/Off Start or stop to save the collected measurement data as log file (logging). AutoCall Generate or terminate calls automatically based on the pre-configured Start/Pause/Stop AutoCall scenario. AutoCall Control Start and stop AutoCall test per mobile port# manually. Manual Capture Start to capture the packets from Ethernet or Modem port Replay Replay the saved logging file to monitor the logging data in the same test environment. NV Read/Write Apply Network Locking such as RAT Lock, 2G/3G Band Lock, LTE Band (Ver.2) Lock, Channel Lock, Cell Lock to test UE. Network Setting with Apply Network Locking to test UE by using Hidden code of test UE. Hidden (Available with Rooting/Kernel device only) Real Time Mapping Monitor the measurement data in digital map in real time. Capture Capture and Save the Active or whole XCAL screen (Main). Active/Main Window Tools Tools such as converting log files from ‘.drm’ to ‘.pcap’, ‘.dlf’, merging, or dividing, compressing the files are included. NW Entry Start/Release the Network Entry process. Start/Release Export Log File Save the measurement data as a separate file. Generate Excel It is activated when the logging file measured by Autocall is loaded as a



<!-- sec-0053 -->
## File

<!-- block-0232 -->
Menu Description Report replay and an Excel Report is generated when clicked. Exit Exit XCAL program.



<!-- sec-0054 block-0233 -->
## Logging On/Off

<!-- block-0234 -->
Signaling messages and packet data collected during field test are saved in log file manually. For details, see Manual Logging.



<!-- sec-0055 block-0235 -->
## AutoCall Start

<!-- block-0236 -->
XCAL generates AutoCall test for voice and data calls based on the pre-configured AutoCall options and scenarios. Various call types are supported; Voice, Video, Telephony Call(WCDMA, LTE,VOLTE, VONR), FTP, HTTP, Iperf, Ping, TraceRT Call, Email, SMS/MMS, YouTube, App, etc. For details, see AutoCal l Logging .

<!-- block-0237 -->
Supported call type varies according to the license type.



<!-- block-0238 -->
'AutoCall Scenario Setting' 창을 보여주며, AutoCall Atlas 설정 화면입니다. AutoCall Setting Alias, Auto Alias, AutoCall Alias, 그리고 Voice, Appl 목록이 보입니다. '123 (Voice_QC-VolTE) TEST_ALTERNATION (Voice_Common)', 'voice_continuous (Voice_Common)', 'voice_Htt88ter (Voice_Common)', 'voice_Htt88ter (Voice_Common



<!-- sec-0057 block-0239 -->
## Auto Alias

<!-- block-0240 -->
Auto Alias tab in the top left corner saves and lists the currently configured AutoCall scenarios. Description of each AutoCall scenario can be added while adding a new Auto Alias.



<!-- block-0245 -->
'Autocall Setting Alias' 탭에서 'Auto Alias'를 선택한 상태로, 'Interface'와 'Description' 두 입력란이 있으며, 'Add/Edit'와 'Del' 버튼이 있는 화면이다.



<!-- block-0246 -->
'Autocall Setting Alias' 탭에서 'Auto Alias'를 선택한 상태로, 'Interface'와 'Description' 두 입력란이 있으며, 'Add/Edit'와 'Del' 버튼이 있는 화면이다.



<!-- sec-0060 block-0247 -->
## Autocall Setting Alias

<!-- block-0248 -->
'Autocall Setting Alias' 탭에서 'Auto Alias' 탭으로 변경되어 있습니다. 'Autocall Setting Alias' 블록에는 'A'가 표시되어 있으며, 'Interface' 카테고리에는 'A'가 입력되어 있습니다. 'Undo', 'Add/Edit', 'Del' 버튼이 보이며, 'Add/Edit' 버튼은 노란색으로 표시되어 있습니다.



<!-- sec-0061 -->
## Autocall Setting Alias

<!-- block-0253 -->
Autocall Alias

<!-- block-0249 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0254 -->
Icon

<!-- block-0250 -->
Item Description Create New Scenario Create a new AutoCall scenario per call type. Create New MultiCall Create a new Multi RAB scenario by using the pre- Multi RAB Scenario configured basic call scenarios.



<!-- sec-0062 -->
## Autocall Setting Alias

<!-- block-0257 -->
Item Description Multi-RAB scenario processes Autocall test for both voice and data calls simultaneously based on the basic call scenarios pre-configured in [AutoCall Setup] window. The two calls are proceeded while the second call is started at the point when the first call’s Traffic Start is started Multi Session Create a new Multi Session scenario by using the pre- configured basic call scenarios. Multi Session scenario processes Autocall test for up to 5 calls in parallel based on the basic call scenarios pre- configured in [AutoCall Setup] window. Up to 5 sessions for different call types can be assigned and processed simultaneously. As an exceptional case, the call type of APP cannot be processed together with the other call types at the same time Group Call Organize groups by using AutoCall scenarios to plan test schedule. Multi Call Run up to 5 Autocalls one by one using pre-configured AutoCall scenarios. Edit Scenario Edit the existing call scenario. Select a call scenario in alias list and click Edit button or double-click a call scenario in the alias list. Delete Scenario Delete the selected existing call scenario. Import existing all call scenarios in *.zaf format. Import Scenario Export the selected call scenario to *.zaf format. Export Scenario Autocall Additional Open [Autocall Additional Setting] window. Setting



<!-- sec-0063 block-0258 -->
## Autocall Common Options

<!-- block-0259 -->
AutoCall Common options are configured for all call types.



<!-- block-0264 -->
'AutoCall logging Option' 옵션을 선택하고 'All Scenarios'로 설정하며 'Additional Delay (Release End~Call End)'가 5 Sec, 'Stop logging when autocall finished'와 'Logging Wave Info.'가 선택된 상태입니다. 'Mobile1'은 'Repeat'가 '1'으로 설정되어 있으며, 'Num' 열에는 '1'부터 '13'까지의 숫자가 있습니다. '



<!-- block-0265 -->
Item Description Display the configured timer information of the call scenario selected in [AutoCall Alias] tab. Timer Information Set the call time sync options for the test with more than one device. Port Sync: Synchronize call start on every call attempt among multiple mobiles. Async: Perform call test independently.



<!-- sec-0066 -->
## Autocall Common Options

<!-- block-0266 -->
© Innowireless Co., Ltd. All rights reserved.



<!-- block-0270 -->
Item Description Cycle: Perform call test in turns. While AutoCall test conducts for multiple mobiles, if [Sync] is selected in [Port] and [Disable] is selected in [Sync] option of Mobile# port, the corresponding mobile is excluded. Select the condition of how to create log file. Click button, and [Log File Setting] window appears. For details, see Menu Bar – Setting – Log File Setting. None: DO Not create and save log file. Per Call: Create and save log file per call. Click […] icon for detailed setting in [Per 1 Call Logging Option] window. AutoCall Logging Option Logging All: Include all information in the logging file. Logging per 1 call exclude Success: Include all information excepting Success call in the logging file. Per 1 call exclude Success (Include before and after call): Include only Success call along with the just before and just after call information in the logging file. Each Scenario: Create and save log file per scenario.



<!-- sec-0068 -->
## Autocall Common Options

<!-- block-0271 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0272 -->
© Innowireless Co., Ltd. All rights reserved.



<!-- block-0276 -->
Item Description All Scenario: Create and save only one log file for whole call test including all call scenario information. Per File Size: Create and save log file splitting based on the configured file size. Per Time: Create and save log file splitting based on the configured time information.



<!-- sec-0070 -->
## Autocall Common Options

<!-- block-0277 -->
Complete the call: Activated when [Per Time] or [Per File Size] option is selected. Create and save logging file up to the configured time additionally from the AutoCall end. In case when the current call in progress is not ended, create and save logging file till the current call in progress is ended.

<!-- block-0278 -->
Split regardless of Call End: Activated when [Per Time] or [Per File Size] option is selected. Create and save logging file based on the configured file size regardless status of the current call in progress.



<!-- sec-0071 -->
## Autocall Common Options

<!-- block-0283 -->
Item Description Additional Delay (Release End~Call End) (sec) When [Per Time] is selected for logging option: Input the allowed maximum time to exceed for logging. When [Per Call] or [Each Scenario] is selected for logging option: Input the time from Release End up to Call End. Stop Logging when AutoCall Finished. Check: Logging is stopped when AutoCall test is stopped. Uncheck: Logging is continued even when AutoCall test is stopped. Logging Wave Information: Check: Create and save logging for MOS wave information. Uncheck: Does not create and save logging for MOS wave information. MOS wave cannot be analyzed. Move Up icon Move the selected call scenario up when more than two call scenarios as assigned in the Call Scheduler table. Move Down icon Move the selected call scenario down when more than two call scenarios as assigned in the Call Scheduler table. Apply the selected call scenario to the same row of the other mobile ports when more than two mobile port is connected Apply the combination of call scenarios of the selected mobile port to the other mobile ports. Delete all call scenarios assigned in the Call Scheduler table. Configure ADB script scenario to operate in Idle section. Export tab [All Info of Call Statistics (JPG)]: Save [Call Statistics] window - [All Info] tab screen as a jpg file when AutoCall test is ended.



<!-- block-0288 -->
Item Description Export Call Statistics Info to Email: Send to the email [Call Statistics] window [Detail Info of Call Statistics (TXT)]: Save [Call Statistics] window – [Detail Info] tab screen as a txt file when AutoCall test is ended. [Detail Info of Call Statistics is all combined (CSV)]: Save [Call Statistics] window – [Detail Info] tab screen as csv file. Sheets are created in the csv file per test UE. By Count Result of MOS Statistics (XLS): Save MOS data as *.xls file format per count. [PESQ or POLQA Information (XLS, CSV)]: Save PESQ and POLQA data as *.xls and *.csv file format. [RTP Info (XLS)]: Save RTP information as *.xls file format. [Cell Statistics Per Cell ID(XLS)]: Save statistical data per cell as *.xls file format file. User Defined KPI(CSV): Save KPIs selected in User defined KPI setting in csv file format. Excel Report (XLS): Save excel report for Autocall test as *.xls file format. Click [Add] button to configure [Logging], [Type], [Data], [Start], and [Stop] in [Setting] window. Configure MOS options. MOS



<!-- sec-0073 -->
## Autocall Common Options

<!-- block-0289 -->
Select the checkbox of [Start Time] and [End Time], and AutoCall test Reservation tab is started and ended automatically as scheduled.



<!-- block-0290 -->
설정 창으로, 'Enabled'와 'Logging' 옵션을 활성화하고 있습니다. 타입은 'Date'로 설정되어 있으며, 날짜는 '2022-07-22'이고 시간은 '10:30:48'입니다. 시작 버튼과 멈춤 버튼 중 하나를 선택하고, 'OK' 또는 'Cancel' 버튼을 클릭할



<!-- block-0295 -->
Item Description Delay time between traffic start and MOS start (ms): Specifies the delay between traffic start and MOS start. Volume threshold value: Sets the volume threshold value. Codec Rese: Reset the Codec after making a call with the set value. Call Control tab Always remind me to start: Select the checkbox and the next call test is started every time OK button is clicked.



<!-- sec-0076 -->
## Autocall Common Options

<!-- block-0296 -->
Ignore NO Tx Speech Packet: If no Tx Speech Packet is received, the call will not be dropped.

<!-- block-0297 -->
Auto-pause when no response by AT command: For AutoCall test based on AT Command. Pause the AutoCall test in progress when there is no response from test UE against the corresponding AT command.



<!-- block-0302 -->
Item Description Charging Option-ADB (Android Debug Bridge): Monitor and verify the battery of test UE by using ADB periodically during AutoCall test. * This function may not be supported depending on the device. Battery Option - This function stops or restarts Autocall by limiting the capacity of the battery being charged. Autocall Restart & Limit Charging capacity (80~90)(%): When the remaining battery level is set between 80 and 90%, charging stops and Autocall resumes. Charge start capacity (50~70) (%): When the remaining battery level is set between 50 and 70%, charging stops and Autocall resumes. Autocall Stop capacity (10~40) (%): When the remaining battery level is set between 10 and 40%, charging stops and Autocall resumes. Retry Auto entry at next call on Drop and Pending (with Keep WiMAX (WiBro)/LTE con): This option is used along with [Keep Con.] option. When a Keep con. tab Drop or Pending event is declared, XCAL attempts network entry in the next call. Skip calls on setup fail of 1st call (with Keep con.) Wait Time: This option is used along with [Keep Con.] option. When the 1st call’s event is declared to Setup Fail, skip the rest of calls. Release on abnormal result: When the 1st call’s event is declared



<!-- sec-0078 -->
## Autocall Common Options

<!-- block-0303 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0079 -->
## Autocall Common Options

<!-- block-0308 -->
Item Description to Abnormal Result (Event excluding Success), disconnect UE. Continuous Traffic in Loss Vocoder Packet: Call continues even if Loss Vocoder Packet occurs in the traffic time. Drop Vocoder Packet Timer: If vocoder Packet does not occur for the set time, it is judged as Drop. Success- Code 226 condition Rate: If 226 message appears before Special Option the set success rate. M to M Call End Option: In case of MtoM type voice call, select the terminal referred to when calling end judgement. If not selected, refer to Ter. VoLTE Traffic Start Condition: Set the traffic start condition when measuring VoLTE. Voice call result cause with Pkt Direction: The cause of the call result is indicated by referring to the direction of the packet. Not Open the call statistics window when already opened: If the call statistics window is open, the call statistics window is not opened. To reset mobile when high loss occurs: Execute Mobile Reset when high loss occurs. Apply Logcat for slotted Autocall: Selected Logcat alias is applied to slotted Autocall.



<!-- block-0313 -->
Item Description Multiple Data Support Special Option2 HTTP Web browser: Multisession is available in HTTP Autocall through create new multi call scenario – multi session. Method of finding Get file size: Select the get file size command method Get file size using dir command Do not ask file size Skip Idle at First Call: Skip Idle at First call Start at RRC release (Max waiting time): Start autocall when RRC release. After the set time has elapsed, it operates by default. Delete network connections except for the IP set in Autocall: Does not remove the routing table corresponding to 0.0.0.0. Unchecked is the default.



<!-- sec-0081 -->
## Autocall Common Options

<!-- block-0314 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0315 -->
Autocall Scenario



<!-- sec-0082 -->
## Autocall Common Options

<!-- block-0320 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0331 -->
Item

<!-- block-0332 -->
Description

<!-- block-0321 -->
icon and Autocall Control Setting window appears.

<!-- block-0333 -->
Click



<!-- block-0322 -->
Autocall Control Setting 창이 나타나며, Port 선택은 'Sync'로 설정되어 있습니다. 'Release (in case of using Modem)' 및 'No Sync For Group Calls' 옵션은 비활성화되어 있습니다. Mobile 1은 Sync Group 1, Cycle Group 1, All technology 네트워크 유형, Keep Con Enable로 설정되어 있으며, Mobile 2는 Sync Group 2, Cycle Group



<!-- sec-0084 -->
## Autocall Common Options

<!-- block-0323 -->
Configure the options of Repeat, KeepCon., Sync for multiple mobiles at once in AutoCall Sync Setting

<!-- block-0324 -->
window.



<!-- sec-0085 block-0325 -->
## Repeat

<!-- block-0326 -->
Specifies the number of iterations of the registered scenario.

<!-- block-0334 -->
Sync

<!-- block-0327 -->
Select whether to synchronize the registered port.

<!-- block-0328 -->
Keep Con.



<!-- sec-0086 -->
## Repeat

<!-- block-0337 -->
Keep a PPP connection between multiple PS calls. If it is not selected, XCAL releases PPP connection on every call.



<!-- sec-0087 block-0338 -->
## Network type

<!-- block-0339 -->
network type.

<!-- block-0340 -->
e.x1) [LTE]Co. Call: XCAL starts Idle Start in LTE network, and then the following calls are proceeded in accordance with the call scenario and scheduler.

<!-- block-0341 -->
e.x2) [LTE]Term. After RAT Change: XCAL starts Idle Start in LTE network and terminates test regardless of AutoCall test setting when RAT Change is encountered.



<!-- sec-0088 block-0342 -->
## Group

<!-- block-0343 -->
When [Sync] is selected in [Port], XCAL proceeds AutoCall test per group.

<!-- block-0344 -->
No.

<!-- block-0345 -->
AutoCall test is proceeded in order of sync group number.



<!-- sec-0089 block-0346 -->
## No sync for Group calls

<!-- block-0347 -->
This option is enabled for Group calls is added in Scenario List.

<!-- block-0348 -->
if this option is checked sync will not be applied to all group call and if it is not checked sync will be applied to all group calls.



<!-- sec-0090 block-0349 -->
## Autocall Pause/Stop

<!-- block-0350 -->
### AutoCall Control

<!-- block-0356 -->
-

<!-- block-0351 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0091 block-0352 -->
## Replay

<!-- block-0353 -->
XCAL replays the saved logging file to monitor the measurement data in the same test environment.



<!-- sec-0092 -->
## Replay

<!-- block-0359 -->
1. Select main Menu bar – File – Replay, or click Replay icon in Icon bar.

<!-- block-0360 -->
2. Open window appears. Select a log file to replay and click Open.

<!-- block-0361 -->
3. Replay Control bar appears under the main Icon bar.

<!-- block-0362 -->
4. Replay Control bar appears.



<!-- block-0363 -->
Replay 패널을 보여주며, 'EGNR-Qualcomm' 셰이프 타입을 선택하고, Replay 속도는 '1.000x'로 설정되어 있습니다. '4AllFlexes'와 '1312M3.ddm' 두 파일 중 '4AllFlexes'가 선택되어 있으며, 현재 시간은 '14:05:16.22



<!-- sec-0094 -->
## Replay

<!-- block-0364 -->
5. Select a chipset type and configure replay speed.

<!-- block-0365 -->
| Option | Description |  |
|---|---|---|
| Open | Open existing logging file. |  |
| Play | Start or resume replay. |  |
| Rev. | Reverse replay. |  |
| Pause | Pause replay. |  |
| Stop | Stop replay. |  |
| Chip type | Select a chipset type. |  |
| Speed | Control replay speed (0.5x, 1.0x, 2.0x, 4.0x, 8.0x , etc.). |  |
| Current Time | Show replay process time. |  |
| Time bar | Show replay status. |  |

<!-- block-0366 -->
6. Click Play icon in the Replay Control bar.



<!-- sec-0095 block-0367 -->
## Real Time Mapping

<!-- block-0368 -->
XCAL real-time map supports the following map engines: Smart map, MapXtreme (of MapInfo), TMS(of MapInfo), Google Static Map, Google Map.

<!-- block-0369 -->
Install a Map Engine with a valid license, and configure in XCAL program for each Map Engine type in order to open Map files. Refer to Real Time Mapping for more details.



<!-- block-0374 -->
Real-Time Mapping 화면을 보여주며, 상단에는 'Map Icon Control Bar', 중앙에는 'Parameter List'와 'Legend Display'가, 하단에는 'parameter Table'와 'GPS Status Info'가 표시되어 있습니다. 상단의 'Map Icon Control Bar'에는 'Samsung'과 'SDQNR-S'가, 'Parameter List'에는 'NFR Serv Setups'와 'NFR S



<!-- sec-0097 -->
## Real Time Mapping

<!-- block-0375 -->
Part Description Controls overall map options. Map Control Icon Bar - Scrolls and zooms in/out the map display. - Selects technologies to display in the map. [Map Property icon] - Selects map files by map engine. - Show/hide cell sites. - Manages color legend of BTS, Repeater, Coverage, Serving Line, call events, or etc. Parameter List Selects parameters to be displayed in the map. Legend Display Shows legend color of the selected parameter. Parameter Table Shows parameters in Parameter List in table. GPS Status Info Shows GPS coordinates (longitude, latitude) and speed of test mobile (km/h).

<!-- block-0376 -->
### Map Control Icon



<!-- sec-0098 -->
## Map Control Icon

<!-- block-0381 -->
## Map Control Icons section

<!-- block-0382 -->
## includes map basic controls

<!-- block-0387 -->
(scrolling, zooming in and out,

<!-- block-0388 -->
removing data, selecting

<!-- block-0389 -->
technologies to show in the map)

<!-- block-0383 -->
## along with specialized map

<!-- block-0390 -->
control icon of Map Property

<!-- block-0384 -->
## (selecting map file by map



<!-- sec-0099 -->
## Map Control Icon

<!-- block-0393 -->
## engine, showing/hiding BTS,

<!-- block-0394 -->
## Repeater, coverage, call events,

<!-- block-0395 -->
## serving lines, and etc.)

<!-- block-0396 -->
| Icon name | Icon | Description |  |
|---|---|---|---|
| Map Layer Property |  | Select map files by map engine, shows/hides cell sites, manages color legend of BTS, Repeater, Coverage, Serving Line, call events etc. |  |
| Clear |  | Remove all data displayed in the map. |  |
| Route |  | Place center of the map to the current location. |  |
| Zoom In/Out |  | Zoom in/out the map. |  |
|  |  | map zoom out at a certain percentage |  |
| Pause |  | Pause measurement data displayed on the map in real time |  |
| Your Location |  | Move to the current location. |  |
| Zoom Area Mile |  | Shows the zoom level |  |
| Technology |  | Select a technology |  |
| Scroll Map |  | move the map screen |  |
| Select zoom |  | Zoom in on the selected area |  |
| Mini Map |  | Display mini map in upper left corner |  |



<!-- sec-0100 -->
## Map Control Icon

<!-- block-0401 -->
| Icon name | Icon | Description |  |
|---|---|---|---|
| Enable Trace |  | Show measurement route of existing logging file in the map by extracting from an existing logging file.<br>Able to measure data chasing in the existing test route. |  |
| Map Mark Open/Save |  | Save/Import mark information displayed on map. |  |
| Map Mark Show/Hide |  | Show/Hide mark information display on map. |  |
| Enable Draw |  |  | New Draw: Remove all existing point and text in map to get ready for new configurations. |
|  |  |  | Open: Open existing configurations. |
|  |  |  | Save: Save current configurations. |
|  |  |  | Add path: Add new route. |
|  |  |  | Delete Last: Remove the lastly added route. |
|  |  |  | Add Text: Add text. |
| Distance |  | Display distance between the selected two locations. |  |
| Trace |  | Save GPS information in txt format automatically.<br>Display measurement route by using txt file.<br>Able to remove *.txt file by using [Delete] button. |  |
| Parameter Tree |  | Display parameter tree on the right. |  |



<!-- sec-0101 -->
## Map Control Icon

<!-- block-0406 -->
| Icon name | Icon | Description |  |
|---|---|---|---|
| Parameter Tree |  | Display parameter tree on the bottom. |  |
| Export |  | Export current map file in *.bmp, *.kml, *.gif, *.jpg, and *.mif.<br>Map file exported in *.kml format can be imported to Google Earth. |  |
| Layer Control |  | Import and configures the map file of MapXtreme. |  |



<!-- sec-0102 -->
## Map Control Icon

<!-- block-0411 -->
Map Layer Property

<!-- block-0412 -->
## Map Layer Property selects map

<!-- block-0413 -->
## files by map engine, shows/hides

<!-- block-0419 -->
cell sites, manages color legend of

<!-- block-0414 -->
BTS, Repeater, Coverage, Serving

<!-- block-0420 -->
Line, call events etc. Map

<!-- block-0415 -->
## Map tab selects map engine,

<!-- block-0416 -->
## configure map display options,



<!-- sec-0103 -->
## Map Control Icon

<!-- block-0423 -->
## and configure data offset value in

<!-- block-0424 -->
map.



<!-- block-0425 -->
Longitude: 0, Latitude: 0 Map selection: TMS(Tile Map Service) Map layer: OpenStreetMap Map image file: C:\Users\Vabhi\OneDrive\Desktop\saddda-D-local-trainssss.br



<!-- sec-0105 -->
## Map Control Icon

<!-- block-0426 -->
| Item | Description |
|---|---|
| Offset setting | Input offset of longitude and latitude in map. |
| Map selection | Select a map engine. |
| May layer | Configure theme or map layer of the map engine selected in [Map Selection] filed. |



<!-- sec-0106 -->
## Map Control Icon

<!-- block-0431 -->
BTS

<!-- block-0432 -->
## BTS tab shows or hides BTS with

<!-- block-0433 -->
## symbol per technologies, and

<!-- block-0434 -->
## configures symbol shape, boarder

<!-- block-0435 -->
## and label of BTS symbol to be

<!-- block-0436 -->
## displayed in map per technology.



<!-- block-0437 -->
'Band', 'Border Width', 'Border Color', 'BTS Size', 'Label Gap', 'BTS/Repeater Label', 'Displayed Label Option' 등 다양한 설정을 보여주며, 'CDMA'와 'BTS'가 선택되어 있습니다. 'Background'가 체크되어 있으며, 'CDMA'와 'BTS'가 'FN'과 'Band'로 설정되어 있습니다. 'None'가 선택



<!-- sec-0108 -->
## Map Control Icon

<!-- block-0440 -->
Part Description

<!-- block-0441 -->
BTS Shape



<!-- sec-0109 -->
## Map Control Icon

<!-- block-0444 -->
| Part | Description |
|---|---|
| BTS Shape | Select a shape type of BTS symbol between fan or arrow. |
| Border Setting | Select the checkbox of technologies to show or hide BTS per technology, and configure band, boarder width, boarder color, and symbol size. When two BTS symbols are located at the same location, XCAL displays the smaller BTS symbol on top of the larger one. |



<!-- sec-0110 -->
## Map Control Icon

<!-- block-0449 -->
| Part | Description |
|---|---|
| BTS/Repeater Label | Configure the font size and color of label for BTS and Repeater in map. |
| Display Label Option | Select the checkbox of technology and BTS or Repeater from the combo box and select the checkbox of information to display as label in map. |
| Display Range | Adjust the range of BTS displayed on the map. |



<!-- sec-0111 -->
## Map Control Icon

<!-- block-0454 -->
Repeater

<!-- block-0455 -->
## Repeater tab shows or hides

<!-- block-0456 -->
## Repeater and mother BTS in map,

<!-- block-0457 -->
## and configures repeater link,



<!-- block-0458 -->
label, etc.



<!-- sec-0113 -->
## Map Control Icon

<!-- block-0461 -->
Part Description

<!-- block-0462 -->
Show Repeater Show or hide repeater symbol in map.

<!-- block-0463 -->
Show Link between Repeater and Mother BTS(Node B, RAS, eNB)

<!-- block-0464 -->
Show or hide link between BTS and Repeater as lines and



<!-- sec-0114 -->
## Map Control Icon

<!-- block-0467 -->
Part Description configure the shape, color, and size of the link line. Select BTS-Repeater Select eNB ID or eNB Name as a base parameter to display the link Link Parameter between BTS and Repeater. Repeater Label ”R” Show or hide in map as the Repeater symbol and configure font size and color.



<!-- sec-0115 -->
## Map Control Icon

<!-- block-0472 -->
Serving Line

<!-- block-0473 -->
## Serving Line tab shows or hides

<!-- block-0474 -->
## serving lines of Active, Candidate,

<!-- block-0475 -->
## Neighbor Set, and configure

<!-- block-0476 -->
## colors per technology and Ec/Io

<!-- block-0477 -->
## or RSSI threshold range.

<!-- block-0478 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0479 -->
| Part | Description |
|---|---|
| Show Distance to Active Sector | Show or hide the distance between the current location and the Active Sector. |
| Disable Repeater Serving line | Show or hide Repeater and serving line. |



<!-- sec-0116 -->
## Map Control Icon

<!-- block-0484 -->
| Part | Description |
|---|---|
| WiFi Parameter | Shows the Serving Line for WiFi, and can be viewed based on RSSI, SNR or RTT. |
| Active | Show or hide Serving Line per technology and data range and configure color of serving line per data range. |
| Candidate Monitored Intra | Show or hide Candidate Cell per technology and data range and configure color per data range. |
| Neighbor Detected Inter | Show or hide Neighbor Cell per technology and data range and configure color per data range. |

<!-- block-0485 -->
Custom Draw

<!-- block-0489 -->
Custom Draw tab configures font

<!-- block-0490 -->
size and line color of Polyline or

<!-- block-0491 -->
Polygon lines in map.



<!-- block-0486 -->
'Kirk Link Road'와 'GreenScape'의 지도를 보여주며, 오른쪽에는 'Background'가 체크된 상태로 'Font: ?Eng12'가 표시되어 있습니다. 'Hide MapMark Label' 옵션이 비활성화되어 있습니다. 지도에는 'SP'와 'Swan PlanDwane'가 표시되어 있으며, 'M1'이 지



<!-- sec-0118 -->
## Map Control Icon

<!-- block-0494 -->
Coverage

<!-- block-0495 -->
## Coverage tab configures color of

<!-- block-0496 -->
## coverage line per technology and

<!-- block-0497 -->
data range.



<!-- block-0498 -->
'Coverage Setting' 탭에서 BTS 커버리지 설정을 나타내며, 'Display All of BTS Coverage' 체크박스가 비활성화되어 있습니다. 커버리지 설정은 CDMA와 EVDO 두 가지 기술을 나타내며, 각 단계별로 색상과Ec/Io의 범위가 나열되어 있습니다. 단계 1은 -14dB <= Ec



<!-- sec-0120 -->
## Map Control Icon

<!-- block-0499 -->
Call Event

<!-- block-0500 -->
## The Call Event tab selects call

<!-- block-0501 -->
## events to display in map as



<!-- sec-0121 -->
## Map Control Icon

<!-- block-0506 -->
## symbol and configures symbol

<!-- block-0507 -->
type per call event.



<!-- block-0508 -->
'Greenscape'와 'ni Pranavanandindi Market'의 위치를 보여주며, 오른쪽에는 'Success', 'Fail', 'Traffic Fall', 'Idle Start', 'Traffic Start', 'Call End' 등이 쌓인 경로 파일 경로와 'Show Call Event'에 'Drop', 'Traffic Fail'가 체크된 상태를 나타낸다.



<!-- sec-0123 -->
## Map Control Icon

<!-- block-0509 -->
ETC

<!-- block-0510 -->
## ETC tab configures map display

<!-- block-0511 -->
options.



<!-- block-0512 -->
'Scale' 부분에서 'Monitor Size: 14 Inch'과 'Cellsite Display' 부분에서 'Symbol' 또는 'Number' 중 하나를 선택할 수 있으며, 'Mod' 옵션 아래에는 'Mod0', 'Mod6' 두 가지 모드가 있습니다. 'Mod0'은 붉은색, 'Mod6'은 퓨르스텐색과 터quoise색으로 표시됩니다.



<!-- sec-0125 -->
## Map Control Icon

<!-- block-0517 -->
| Part | Description |
|---|---|
| Show WCDMA(GSM/GPRS) Event | Show or hide WCDMA event in map. |
| Distance Unit | Select a distance unit in map between meter or mile. |
| Scale | Configure map scale (unit: inch). |
| Mod | Select between mod3 and mod6 |
| Cellsite Display | Select symbol or number to display cell site in map. |
| Display Offset | Configure offset of X and Y axis. |

<!-- block-0518 -->
Legend

<!-- block-0519 -->
## Legend tab configures legend of

<!-- block-0524 -->
test UE and parameter per

<!-- block-0520 -->
## technology. Parameter data is

<!-- block-0521 -->
## displayed on the map in



<!-- sec-0126 -->
## Map Control Icon

<!-- block-0527 -->
## accordance with the legend

<!-- block-0529 -->
Item Description Mobile Selection Select a mobile port. Technology Select a technology to configure legend per data range. Selection Parameter List Select parameter to configure legend per data range. Copy from Other Parameter icon



<!-- sec-0127 -->
## Map Control Icon

<!-- block-0534 -->
| Item | Description |
|---|---|
| Copy from Other Parameter icon | Import existing legend setting which is applied to another parameter. |
| Batch Range icon | Configure range automatically in accordance with data range option. |
| Delete All Range icon | Delete all legend configurations for the selected parameter. |
| Add Range icon | Add more data range. |



<!-- sec-0128 -->
## Map Control Icon

<!-- block-0539 -->
| Item | Description |
|---|---|
| Delete Range icon | Delete the selected legend setting. |
| Save icon | Save all legend setting in *.lgd format. |
| Load icon | Import existing legend setting in *.lgd format. |



<!-- sec-0129 block-0540 -->
## Layer Control

<!-- block-0541 -->
For MapX/MapXtreme map engine, Map Layer Control icon adds map layer or

<!-- block-0542 -->
configure map properties by right clicking the map mother tree (Map1) or clicking Add icon at the top. Map properties can be configured by using the various configuration tabs at the bottom.

<!-- block-0543 -->
This option is Not applicable for TMS map.



<!-- block-0548 -->
'Layer Control' 창을 보여주며, 'Map1' 레이어의 설정을 나타내며, Zoom( widow width)가 5.215 mi, Map scale가 1:16.520, Center of window의 X와 Y값이 모두 0.000 deg, Rotation angle이 0 deg로 표시되어 있습니다. OK, Apply, Cancel 버튼이



<!-- sec-0131 block-0549 -->
## Tools

<!-- block-0550 -->
### Integrated converter

<!-- block-0551 -->
Integrated converter is used for extracting packet messages and log messages from log file as *.pcap and *.txt file. Also, for converting *.drm format file to Chipset file, *.drmg merge file.

<!-- block-0552 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0553 -->
| Item | Description |
|---|---|
| Extract – pcap (*.pcap) | Packet: Extract packet messages from log file as *.pcap file<br>LTE/NR L3 Message: Extract L3 messages from log file as *.pcap file |
| Extract – Logcat | Extract Logcat messages from log file as *.txt file |



<!-- sec-0132 -->
## Integrated converter

<!-- block-0558 -->
| Item | Description |
|---|---|
| All file Size | Save extracted messages as one file |
| Per File Size | Save extracted messages in File of specified size |
| Convert to – Chipset File | Convert DRM file to Chipset file (*.sdm file format) |
| *.drm (Supported sdm, istp, muxraw, hdf) | Convert chipset file (Supported sdm, istp, muxraw, hdf) to *.drm file format |
| *.drmg Merge | Convert selected log files in one file *.drmg format |
| Expand All | Enabled in divide mode,Expand all single  calls  to be  visible |
| Collapse All | Collapse singles calls in one call |



<!-- sec-0133 block-0559 -->
## Convert to PCAP (Mobile IP Packet)

<!-- block-0560 -->
format. Convert log file in which the value is shown in the PPP Frame message to *.PCAP



<!-- block-0561 -->
'Convert PPP Frames' 프로그램의 화면을 보여주며, 'Select Packet Type'에 'Qualcomm WCDMA/LTE'가 선택되어 있고, 'Separate file size'가 '1000 MB'로 설정되어 있습니다. 'Output Directory'에 100/100이 표시되며, 'Go Convent' 버튼이 있습니다. 사진에는 'C:\windows-



<!-- sec-0135 -->
## Convert to PCAP (Mobile IP Packet)

<!-- block-0562 -->
| Item | Description |
|---|---|
| Select Packet Type | Select type of packet message |
| Separate file size | Save converted file per file |
| Output Directory | Select file path to save PCAP file |
| Go Convert | Convert DRM file to PCAP file |



<!-- sec-0136 block-0567 -->
## Convert to PCAP (Ethernet & PPP)

<!-- block-0568 -->
Convert log file whose values are displayed in the Message Packet capture viewer to *.PCAP file



<!-- block-0569 -->
'c:\windows\system32' 폴더 내에 'VCA5L' 폴더가 있는 것을 보여줍니다. 'VCA5L' 폴더 안에는 'adbd_v37', 'AIS_Scenario', 'AutoCall.opg', 'Broadcom', 'ClientUpdate', 'Config', 'DFA', 'diameter', 'DMD', 'fmsuitest', 'Driver',



<!-- block-0570 -->
'Name', 'Size', 'Path' 열이 있는 빈 표, 'Convert to text' 체크박스, 'Output Directory' 입력란, 그리고 'Go Convent' 버튼이 있는 화면을 보여줍니다. 'Output Directory'란에 경로가 입력되어 있고, 'Go Convent' 버튼이 하단에 있습니다.



<!-- sec-0139 -->
## Convert to PCAP (Ethernet & PPP)

<!-- block-0571 -->
| Item | Description |
|---|---|
| Convert to Text | Convert log file to *.txt file |
| Output Directory | Select file path to save PCAP file |
| Go Convert | Convert log file to PCAP file |



<!-- sec-0140 block-0572 -->
## Convert to AOF (Accuver Open Format)

<!-- block-0573 -->
Convert DRM log file to AOF file format.



<!-- block-0578 -->
'Convert to AOFD/ACCUVER Open Format' 창을 보여, DRM 디렉토리가 'C:\Program Files (x86)\Accuer\VCAL_5_J\LogData\20240909\04\Mobile1'이고, 저장 디렉토리가 'C:\Users\abhi\OneDrive\Desktop\view folder (2)'입니다. 파일 목록



<!-- sec-0142 -->
## Convert to AOF (Accuver Open Format)

<!-- block-0579 -->
| Item | Description |
|---|---|
| Sampling Rate | Select Sampling Rate for converting to AOF |
| DRM Directory | Select file path to choose DRM file from folder |
| Save Directory | Select file path to save AOF file |
| Go Convert | Convert DRM file to AOF file |
| Close | Close the window |



<!-- sec-0143 block-0580 -->
## Log Merge to DRMG

<!-- block-0581 -->
Selected log files are merged to create one file and saved in *.drmg file format.



<!-- block-0582 -->
'Log Merge To DRMG 1.0.0.1' 프로그램의 창으로, 두 개의 리스트가 표시되어 있습니다. 왼쪽은 'Name', 'Size', 'Type' 열에 데이터가 있고, 오른쪽은 비어 있습니다. 'Go Merge' 버튼이 하단에 있습니다. 상단에는 "(20D04FE0-3AEA-1069-A



<!-- sec-0145 -->
## Log Merge to DRMG

<!-- block-0587 -->
| Item | Description |
|---|---|
|  | Select the directory to choose log files |
|  | Go to the parent folder |
|  | View log files in icons |
|  | View log files as icons in two columns |
|  | View log files vertically aligned |
|  | View log files vertically aligned in two columns |
| Go Merge | Merge selected log files in *.drmg format |



<!-- sec-0146 block-0588 -->
## Log File Divider

<!-- block-0589 -->
Divide selected log file into smaller log files based on autocall scenario or time.

<!-- block-0590 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0591 -->
| Item | Description |
|---|---|
| Open | Select log files |
| Close | Remove selected log file or All log files |
| Divide | Divide log file |
| Setting | Set output directory to save divided log file |
| Per File Size | Divide log file based on file size |



<!-- sec-0147 block-0596 -->
## Log File Compression

<!-- block-0597 -->
Compress all log file present in selected directory in *.zip or *.7z file format.



<!-- block-0598 -->
'Log File Compression' 창을 보여, 디렉토리 경로가 'C:\Program Files (x86)\Accuver\VCAL5_i\LogData\202409\04\', 'zip (With *.dm, *.scn) Post-Processing Compression' 또는 '7z (With *.dm, *.scn) Post-Processing Compression' 중 하나를 선택하고, 'Delete



<!-- sec-0149 -->
## Log File Compression

<!-- block-0599 -->
| Item | Description |
|---|---|
| Directory | Select file path |
| *.zip Post-processing Compression | Compress all log files present in directory in one file of *.zip format |
| *.7z Post-processing Compression | Compress all log files present in directory in one file of *.7z format |
| Delete Original File | Delete the original file from directory after compression |
| Each DRM | Compress each DRM file separately |
| Compress | Compress DRM files |
| Close | Close the window |



<!-- sec-0150 block-0600 -->
## Export Log File

<!-- block-0601 -->
Selected parameters can be saved as a separate log file in *.xls, *.csv, and *.txt format.



<!-- block-0606 -->
'Export Log File' 창을 보여, 'Log Information (Include Drive route)', 'User Defined KPI', 'Autoscall Statistics', 'L3 Message' 중 'User Defined KPI' 설정을 선택하고, 'Qualcomm', 'LTE(Adv)/Q', 'NBIoT-Q', 'WCDMA', 'GSM/GPRS', 'HSUPA', 'HSDPA', 'HSUPA', '



<!-- sec-0152 -->
## Export Log File

<!-- block-0607 -->
| Item | Description |
|---|---|
| Export Item | Select the log types such as Log Information (Include Drive Route), User Defined KPI, Autocall Statistics, L3 Message to be included in the exported file. |
| User defined KPI Setting - Favorite | Select parameter in the parameter tree and save the selected parameter combination as a favorite by clicking [Add] button and can be re-used the parameter combination in the next time. |
| Add/Delete/Export/Import | Add, delete, export, import Favorite file. |
| DRT Scanner Time | Select the checkbox if the file to export needs to include DRT scanner time information. |
| Include GPS Info | Select the checkbox if the file to export needs to include GPS information. |
| Include Inbuilding Point | Select the checkbox if the file to export needs to include the test point information for the Inbuilding test. |
| Min, Max, Count | Select the checkbox if the file to export needs to include min, max, count information of the selected parameters. |
| Export throughput(avg) info per mobile | Include average throughput information by the mobile device. |



<!-- sec-0153 -->
## Export Log File

<!-- block-0612 -->
| Item | Description |
|---|---|
| Export Column Option | [With valid Column]: Export the columns with valid data only.<br>[With Full Column Alignment]: Export all columns from the logging start up to the logging end by sampling in 1 second unit. |
| File Type | Select a file type to export. (*.xls, *.xlsx, *.csv, *.txt, *.xml) |
| Convert Log… | Select a log file to export. |



<!-- sec-0154 block-0613 -->
## Generate Excel Report

<!-- block-0614 -->
Generate Excel Report is activated when Replaying a log file. While Replaying a log file, Go to File and click on Generate excel report, following Pop up will occur. You can Open excel report or go to folder. Check screenshot of TMS map is included in report(when using TMS map).



<!-- block-0615 -->
"Success" 창에 "Report has been created."라고 쓰여 있으며, 'File Open', 'Folder Open', 'OK' 버튼이 보입니다.



<!-- sec-0156 -->
## Generate Excel Report

<!-- block-0619 -->
Exit

<!-- block-0616 -->
XCAL closes all settings and data monitoring windows opened in the workspace and exits the program.



<!-- sec-0157 -->
## Generate Excel Report

<!-- block-0623 -->
The setting menu includes basic setting menus including Port Setting, Mobile Alias Setting, MDN Setting etc.

<!-- block-0624 -->
| Item | Description |
|---|---|
| Port Setting | Configure the serial communications of external devices (mobile phones, GPS, Scanner, and so on, which are physically connected to XCAL HW) in XCAL SW. |
| Mobile Alias Setting | Configure chip type, phone model, Logmask, data port and others for test UE. |
| MDN Setting | Configure MIN Number registered to the test UE automatically. |
| Log File Setting | Configure save path, file name, and others for log file. |
| BTS Manager | BTS, Repeater information displayed on Map can be added, edited, or imported/exported. |
| Alarm Setting | Notify important events with audible alarm. |
| Color Setting | Set the colors of messages or background on Table, Graph, Window. |
| Cell site Color Setting | Set the color of each Cell ID. This color is useful for comparing cells in Cell Measurement window. |
| Key Setting | Set the shortcut key for the desired option. |



<!-- sec-0158 -->
## Generate Excel Report

<!-- block-0629 -->
| Item | Description |
|---|---|
| RF Condition Autocall Setting | Configure RF condition and declare No Service event when satisfying the configured RF condition. |
| UAC Alarm Setting | Alarm occurs when User Account Control is not selected. The alarm can be turned off in UAC Alarm Setting. |
| Battery Charging Setting | Set how to control Autocall considering the Battery capacity information offered by Android device. |
| Airplane Mode (ESP) | Turn on/off Airplane mode of or reboot the selected device (Mobile Reset) |
| Mobile GPS Setting | Set Mobile GPS(Android). |
| Dip Switch Setting | Set Dip Switch |
| IP Packet Preference | Set the related options to Packet capture such as Protocol Preference, Decode as, Manual Capture setting etc. |
| Device Control | Device Control includes the windows related to the features controlling test UE. |
| Save All Settings | Save all settings in *.set format. |
| Load All Settings | Import the existing setting in *set format. |



<!-- sec-0159 block-0630 -->
## Port Setting

<!-- block-0631 -->
Port Setting configures the serial communications of external devices (mobile phones, GPS, Scanner, etc. that are physically connected to XCAL HW) in XCAL SW.



<!-- block-0636 -->
'Port Setting' 창을 보여주며, 모바일 Alias, 인터페이스, 포트, 장치, Time Sync 등이 설정되어 있습니다. 모바일 Alias에는 'SGBR_HiSocTest', 'SGBR_Meflatek', 'SGBR_HTE_Test', 'SGBR_GTR_test', 'SGBR_QC_Default', 'SGBR_QC_Default(D



<!-- sec-0161 block-0637 -->
## Airplane mode On/Off(ESP)

<!-- block-0638 -->
Turn on and then turn off Airplane Mode during the port setting automatically.



<!-- sec-0162 block-0639 -->
## Port Setting Alias

<!-- block-0640 -->
Port Setting Alias tab configures serial communication between XCAL software, and the test UE connected to the mobile port of XCAL HW.



<!-- block-0645 -->
Port Setting Alias가 'Auto Alias'로 설정되어 있고, 'SS+QC-smart'가 선택되어 있습니다. Interface는 'SS + QC -smart'로 표시되며, Unta, Add/Edit, Del 버튼이 있습니다. Airplane mode On/Off(ESP)가 선택되어 있습니다.



<!-- sec-0164 -->
## Port Setting Alias

<!-- block-0646 -->
| Item | Description |
|---|---|
| Interface | Save and list up the configured port setting as an interface name. |
| Undo | Undo the previous job. |
| Add/Edit | Add or edit port setting. Once all port settings are completed, click this button. |
| Del | Delete the selected port setting alias. |



<!-- sec-0165 block-0647 -->
## Auto Alias

<!-- block-0648 -->
Auto alias configures only the interface for each mobile device.



<!-- block-0649 -->
'Auto Alias' 탭에서 'sm-qc'와 'smart-voice'가 선택되어 있고, 'sm-qc1'은 'default volte'로 설정되어 있습니다. 인터페이스는 'sm-qc'로, 설명은 'smart - voice'입니다. 'Add/Edit' 버튼과 'Del' 버튼이 보입니다.



<!-- sec-0167 -->
## Auto Alias

<!-- block-0654 -->
| Item | Description |
|---|---|
| Interface | Save and list the configured interface as an interface name. |
| Description | Enter text in the description tab. |
| Add/Edit | Add or edit Auto alias. Once all interfaces are selected, click this button. |
| Del | Delete the selected Auto alias. |

<!-- block-0655 -->
Mobile Alias



<!-- block-0656 -->
'Port Setting Alias', 'Auto Alias', 'Mobile Alias' 탭 중 'Mobile Alias' 부분을 보여주며, '5GNR-QC_Smart_Default'가 선택되어 있고, '5GNR-Qualcomm'와 '5GNR-Samsung' 두 폴더 아래에 '5GNR-LTE-QC_Smart_Default'와 '5GNR-SS_Smart_Default' 등이 있습니다.



<!-- sec-0169 -->
## Auto Alias

<!-- block-0660 -->
Mobile#



<!-- block-0657 -->
'iPortSetting' 화면을 보여주며, 모바일 앱과 인터페이스, 포트 설정 등이 표시되어 있습니다. 모바일 앱은 'HiConic', 'HiText', 'HiSri_Default_VoLTE', 'Visi_Smart_Default', 'Mediatek', 'HTK_Smart_Default', 'HTK_test', 'Qualcomm', 'QC_Default(DDS



<!-- sec-0171 -->
## Auto Alias

<!-- block-0663 -->
| Item | Description |
|---|---|
| Interface | Select a mobile alias configured in Mobile Alias Setting from the combo box. |
| Mobile Alias Setting icon | Click [Mobile Alias Setting] icon to configure mobile alias setting. |
| DM Port | Select a port to receive DM message.<br>In common cases, [Serial Port] is selected. |
| Mdm/Net Adpt. | Select network adaptor of the test UE. |
| AT Port | Select a port to transmit AT command. |
| ADB Device | Select a device to transmit ADB Command. |

<!-- block-0664 -->
GPS

<!-- block-0665 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0666 -->
| Item | Description |
|---|---|
| Type | Select a GPS type.<br>If the mobile type in Android OS is selected, more than one UE must be synced. |
| Port | Select a COM port to receive the GPS location information.<br>COM Port information can be found from [Device Manager]. |
| Baud | Select the communication speed with GPS. |
| Flow Ctrl. | Select a flow control type. |
| Time Sync. | Select [Use Time Sync] to synchronize time information using GPS. |

<!-- block-0667 -->
Scanner



<!-- sec-0172 -->
## Auto Alias

<!-- block-0672 -->
Select the checkbox for a scanner which is physically connected to XCAL HW and configure Scanner information.

<!-- block-0673 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0674 -->
| Item | Description |
|---|---|
| Interface | Select a scanner interface name configured in [Alias Setting]. |
| COM Port1,2 | Select COM Port to connect scanner. |
| Log With | Select mobile to save scanner log data along with mobile log data. |

<!-- block-0675 -->
Alias Setting

<!-- block-0676 -->
Scanner Alias Setting window appears. This window supports Scanner setting.



<!-- block-0677 -->
Alias Setting 창으로, Scanner가 MX-Flex 인터페이스로 설정되어 있으며, Scanner Type은 PCTEL MX-Flex입니다. Not Supported L3 Msg 옵션을 선택하고, Internal GPS 체크박스가 비활성화되어 있습니다. Select Device ID에 0이 선택되어 있으며, OK와 Cancel 버튼이 있습니다.



<!-- sec-0174 -->
## Auto Alias

<!-- block-0678 -->
Item Description Scanner Scanner Alias(setting)s configured in Interface are saved and displayed Add/Edit, Del Save/Edit/Delete the scanner alias(setting) displayed. Interface Enter a scanner interface name in the [Interface] entry field. [Scanner Type]: Select a scanner type. Scanner [Read Scanner Info]: Search the connected scanner and display driver in [Select Device ID] field at the bottom



<!-- sec-0175 -->
## Auto Alias

<!-- block-0683 -->
automatically. Once the driver is searched and displayed, click [Add/Edit] button to complete the configuration.



<!-- sec-0176 block-0684 -->
## Mobile List

<!-- block-0693 -->
All connected mobile devices are displayed.



<!-- block-0685 -->
'Mobile List'와 'Setting' 창을 보여줍니다. 'Mobile List'에는 'SM-A546E'와 '2. SM-A057F'가 있습니다. 'App_Ver: 1.06'이 두 개 모두 표시되며, 'DEVICE_ID: 356080123775738'와 'LINE1_NUM: 91



<!-- sec-0178 block-0686 -->
## Other Buttons

<!-- block-0687 -->
### The other

<!-- block-0688 -->
| Button | Description |
|---|---|
| Set PortWizard | Configure DM port, Modem/Network Adapter, AT Port of mobile port automatically in accordance with the mobile information configured in [Mobile Alias Setting] window.<br>[Set PortWizard] does not work depending on mobile type. |
| Device Manager | Open [Device Manager] window of the host PC. |
| Packet Module | Enable or Disable packet module for all mobile devices. |
| Automatic Setting | Configure Port Setting automatically per mobile chipset type by transmitting ADB command. |



<!-- sec-0179 block-0689 -->
## Mobile Alias Setting

<!-- block-0690 -->
Mobile Alias Setting configures chip type, phone mobile, logmask, data port, and others of test UE. The option in Mobile Alias Setting window varies depending on the selection of Chip Type.



<!-- block-0696 -->
'Mobile AliasSetting' 화면을 보여주며, 5GNR-QC_Smart_Default, LTE-Quacomm, LTE-Samsung(FDD), LTE-QC_Smart_Default, NB16T-Neul 등 다양한 기기의 설정을 나타내며, LogMask, MobileMessage, LogFileAlias, Alias 등 설정 항목을 포함하고 있습니다. Interface는 5GNR-QC_Smart_Default로



<!-- sec-0181 block-0697 -->
## MDN Setting

<!-- block-0698 -->
MDN Setting detects and applies phone number(MIN number) of the registered test UE automatically by clicking Get MDN button in the lower left corner.



<!-- block-0699 -->
'MDN Setting' 창을 보여, MQ01~006 항목에 '918591236079'과 '918591215530'이 표시되어 있습니다. 'Get MDN Method'은 'Auto'로 설정되어 있으며, 'LTE/5SGNR'가 선택되어 있습니다. 'GET IMSI' 버튼이 활성



<!-- sec-0183 -->
## MDN Setting

<!-- block-0700 -->
| Item | Description |
|---|---|
| M001~ xxx | Display phone number of each mobile port. |
| Get MDN Method | Select the methodology how to bring the phone number of test UE.<br>[Auto]: Select appropriate command automatically.<br>[ADB]: Get the phone number by using ADB Command.<br>[QC]: Get the phone number by using QC Command.<br>[User Setting]: Configure the phone number manually. |
| VoLTE Reg | Change MDN to the number of which VoLTE SIP registration message occurs. |



<!-- sec-0184 -->
## MDN Setting

<!-- block-0705 -->
occurs. GET MDN Get phone number. M to M Get the phone number by dialing up to the opposite mobile each other. Import Import existing phone number information. Export Export the phone number information per mobile port. CDMA/WCDMA/WiBro/ Display different colors per technologies. LTE/5GNR GET IMSI Get IMSI of test UE.



<!-- sec-0185 block-0706 -->
## Log File Setting

<!-- block-0707 -->
Log File Setting configures various detailed options related to log file.



<!-- block-0712 -->
'Log File Setting' 화면을 보여주며, 로그 파일 경로 설정, 로그 파일 형식, 파일 이름 형식, 로그 로딩 시작 및 오토파일 등 다양한 설정 옵션을 포함하고 있습니다. 로그 파일 경로는 'C:\Program Files (x86)\Accuver\XCAL5_i\LogData'로 기본 경로에 저장되며, 사용자



<!-- sec-0187 -->
## Log File Setting

<!-- block-0716 -->
Item

<!-- block-0717 -->
Description

<!-- block-0713 -->
Log File Path



<!-- sec-0188 -->
## Log File Setting

<!-- block-0720 -->
[Save log file at default path]: Save logging file in default path.

<!-- block-0721 -->
[Save log file at the user defined path]: Save logging file in the folder you designated. You may

<!-- block-0722 -->
change the save path by clicking icon.

<!-- block-0723 -->
[Add then default path (Year/Month/Day) at the user defined path]: Include date

<!-- block-0724 -->
(Year/Month/Day) in logging file name.

<!-- block-0725 -->
[Add log file path]: Save log file in the secondly configured path from the next call if the default

<!-- block-0726 -->
storage path capacity is left less than 5%

<!-- block-0727 -->
Inbuilding Log File path



<!-- sec-0189 -->
## Log File Setting

<!-- block-0732 -->
[Save Log File at Default Path]: Save the inbuilding log file in the default directory. Default path is

<!-- block-0733 -->
automatically configured.

<!-- block-0734 -->
[Save Log File at the User Defined Path]: Click … icon to designate a directory where the inbuilding

<!-- block-0735 -->
log file to be saved.

<!-- block-0736 -->
Support Chipset original format

<!-- block-0737 -->
[Qualcomm Chipset Format(*.mdm)]: For Qualcomm chipset data. Save logging file in *.mdm

<!-- block-0738 -->
format.

<!-- block-0739 -->
(*.muxraw )]: For Mediatek chipset data. Save

<!-- block-0740 -->
[Mediatek Chipset Format

<!-- block-0741 -->
logging file in *.muxraw format.

<!-- block-0742 -->
Log File Name



<!-- sec-0190 -->
## Log File Setting

<!-- block-0747 -->
[Naming Method]: Configure how to name log files.

<!-- block-0748 -->
[Default Logging]: Default log file name.

<!-- block-0749 -->
[Based on Date (YYYYMMDD)] Create log file name including date information of year, month,

<!-- block-0750 -->
and date.

<!-- block-0751 -->
[Append HHMM (24Hour)]: Create log file name including hour and minute information.

<!-- block-0752 -->
[Additional Name]: Add index strings at log file name.

<!-- block-0753 -->
[Interface Name]: Add interface name at the back of logging file.

<!-- block-0754 -->
[AutoCall Scenario Name]: Add AutoCall Scenario name at the back of logging file.



<!-- sec-0191 -->
## Log File Setting

<!-- block-0759 -->
[Chip Type]: Add the [Chip Type] configured in [Mobile Alias Setting] in the end of logging file.

<!-- block-0760 -->
- Phone Model: Add the [Phone model] in the end of logging file.

<!-- block-0761 -->
- File Size: Add the [File Size] at the end of logging file.

<!-- block-0762 -->
[Log File Name Extension]: Click [Setting] button to add more information such as vendor, model,

<!-- block-0763 -->
tech, location, tester name, etc.

<!-- block-0764 -->
Enter %yyyy%, [User Prefix]: Add file name as a prefix.

<!-- block-0768 -->
%mm%, %dd%, %hh%, %nn%,

<!-- block-0769 -->
%hh%, %ss% to create a log file

<!-- block-0765 -->
## name including year, month, day,



<!-- sec-0192 -->
## Log File Setting

<!-- block-0772 -->
## hour, minute and the second

<!-- block-0773 -->
information

<!-- block-0774 -->
## User postfix: Add file name as a

<!-- block-0775 -->
## postfix. Enter %yyyy%, %mm%,

<!-- block-0776 -->
## %dd%, %hh%, %nn%, %hh%,

<!-- block-0777 -->
## %ss% to create a log file name

<!-- block-0778 -->
## including year, month, day, hour,



<!-- sec-0193 -->
## Log File Setting

<!-- block-0783 -->
## minute and the second

<!-- block-0784 -->
information.

<!-- block-0785 -->
Auto Logging Start

<!-- block-0786 -->
[Start logging automatically when Port Setting is completed]: Start logging as soon as Port Setting

<!-- block-0787 -->
is completed.

<!-- block-0788 -->
Autocall Pop-up Option

<!-- block-0789 -->
[Log file Saving without asking file name confirmation]: Save log file without additional screen

<!-- block-0790 -->
for the configuration of log file name and path.

<!-- block-0791 -->
After Autocall

<!-- block-0792 -->
[Upload Logfile after AutoCall]: Upload logging file onto FTP server as soon as logging is ended.



<!-- sec-0194 -->
## Log File Setting

<!-- block-0797 -->
[Host]: Input IP or URL of server.

<!-- block-0798 -->
[Dir]: Designate the directory.

<!-- block-0799 -->
[Port]: Select 21(FTP) or 22(SFTP).

<!-- block-0800 -->
[Passive Mode]: In passive mode.

<!-- block-0801 -->
[User ID]: Input user ID to log in.

<!-- block-0802 -->
[Password]: Input password.

<!-- block-0803 -->
[Connect]: Connect to the configured host.



<!-- sec-0195 -->
## Log File Setting

<!-- block-0808 -->
[Convert Log File to PCAP after AutoCall]: Convert the logging file to PCAP format after AutoCall

<!-- block-0809 -->
test is completed.

<!-- block-0810 -->
## [LTE/NR L3 message]: Separate

<!-- block-0811 -->
## PCAP format file is created for

<!-- block-0812 -->
## LTE/NR L3 messages.

<!-- block-0813 -->
Manual Logging

<!-- block-0814 -->
[Upload Logfile after Manual Logging]: Upload logging file onto FTP server as soon as logging is

<!-- block-0815 -->
ended.

<!-- block-0816 -->
[Host]: Input IP or URL of server.



<!-- sec-0196 -->
## Log File Setting

<!-- block-0821 -->
[Dir]: Designate the directory.

<!-- block-0822 -->
[Port]: Select 21(FTP) or 22(SFTP).

<!-- block-0823 -->
[Passive Mode]: In passive mode.

<!-- block-0824 -->
[User ID]: Input user ID to log in.

<!-- block-0825 -->
[Password]: Input password.

<!-- block-0826 -->
[Connect]: Connect to the configured host.

<!-- block-0830 -->
Manual Logging

<!-- block-0827 -->
[Keep Logging]: Keep manual logging in progress when you start AutoCall.



<!-- sec-0197 -->
## Log File Setting

<!-- block-0833 -->
[Per File Size]: Save log file splitting based on the configured file size.

<!-- block-0834 -->
[Per Time]: Save log file splitting based on the configured time information.



<!-- sec-0198 block-0835 -->
## Log File Compression

<!-- block-0836 -->
Select option how to compress log file.

<!-- block-0837 -->
[*.drx, *.scx (Without *.drm, *.scn) Real-time Compression]: Compress log file to *.drx excluding

<!-- block-0838 -->
*.drm and *.scn.

<!-- block-0839 -->
[*.zip (With *.drm, *.scn) Post-Processing Compression]: Compress log file in *.zip including *.drm

<!-- block-0840 -->
and *.scn after logging is completed.



<!-- sec-0199 -->
## Log File Compression

<!-- block-0845 -->
[*.7z (With *.drm, *.scn) Post-Processing Compression]: Compress log file in *.7z including *.drm

<!-- block-0846 -->
and *.scn after logging is completed.

<!-- block-0847 -->
[Password]: Activated only when *.zip and *7z compression type is selected. Enter the password

<!-- block-0848 -->
of the compressed log file.

<!-- block-0849 -->
[Delete Original File(drm) of *.zip/*.7z]: Delete original drm file of *.zip/*.7z.

<!-- block-0850 -->
Compression without confirmation: Compresses immediately without asking for confirmation when

<!-- block-0851 -->
. logging

<!-- block-0852 -->
Log File Size Reduction

<!-- block-0853 -->
[Logging Packet Message] : Save packet messages in log file.



<!-- sec-0200 -->
## Log File Compression

<!-- block-0858 -->
[Separate Wave Parameter from drm files]: Extract Wave parameters from drm file and save

<!-- block-0859 -->
separately.

<!-- block-0860 -->
[IP Download Throughput Threshold]: Save packet messages separately if it is higher than the

<!-- block-0861 -->
configured DL throughput.

<!-- block-0862 -->
[IP Upload Throughput Threshold]: Save packet messages separately if it is higher than the

<!-- block-0863 -->
configured UL throughput.

<!-- block-0864 -->
[Separate TCP/IP message from drm files]: Activated only when Logging Packet Message is

<!-- block-0865 -->
selected. Extract and save TCP/IP related messages from drm log file.



<!-- sec-0201 -->
## Log File Compression

<!-- block-0870 -->
[Separate Logcat Messages From drm file (txt)]: Save logcat messages separately in *.txt file.

<!-- block-0871 -->
[Separate Logging Option]: Activated only when Separate TCP/IP message from drm files is

<!-- block-0872 -->
selected.

<!-- block-0873 -->
[Same with drm files]: Save the separated TCP/IP messages as the same type of drm file.

<!-- block-0874 -->
[Per Call]: Save the TCP/IP messages per call unit if it is bigger than the configured [Call

<!-- block-0875 -->
Throughput Threshold].



<!-- sec-0202 -->
## Log File Compression

<!-- block-0880 -->
[Save Packet File and Wave Parameter File(drmw) at the User defined Path & Folder]: Activated

<!-- block-0881 -->
only when Separate Wave Parameter from drm files is selected. *.drmw file is separately saved at

<!-- block-0882 -->
the designated directory.

<!-- block-0883 -->
[Qualcomm DM Message Sampling]: Reduce the Qualcomm log file size by reducing the log sampling

<!-- block-0884 -->
rate

<!-- block-0885 -->
Special Logging Option

<!-- block-0886 -->
[Special Logging Option (Speed)]: Include all the selected data in the log file at enough speed. If

<!-- block-0887 -->
the speed is slower than the configured speed, particular data is included in the log file.



<!-- sec-0203 -->
## Log File Compression

<!-- block-0892 -->
[Special Logging Option (Location)]: Include the configured locational data in log file.

<!-- block-0893 -->
[Type]: Select area type.

<!-- block-0894 -->
[Center Point Lon/Lat]: Input longitude and latitude of the location.

<!-- block-0895 -->
[Width/Length]: Input width and length of the location.

<!-- block-0896 -->
[Set to Current Location]: Click this button to configure locational information with the current

<!-- block-0897 -->
location.

<!-- block-0898 -->
DRM, AOF log mode

<!-- block-0899 -->
DRM (Binary format) log mode: Save as drm file.

<!-- block-0900 -->
AOF (Text format) log mode: Save as *.aof file.



<!-- sec-0204 -->
## Log File Compression

<!-- block-0905 -->
Sampling Rate

<!-- block-0906 -->
Additional Sampling Option

<!-- block-0907 -->
BTS Manager

<!-- block-0908 -->
## BTS, Repeater information

<!-- block-0909 -->
## displayed on Map can be added,

<!-- block-0910 -->
## edited, or imported/exported.

<!-- block-0911 -->
## Please refer to Displaying B TS /

<!-- block-0912 -->
## Repeater / Serving Line /

<!-- block-0913 -->
## Coverage for more details.



<!-- sec-0205 block-0918 -->
## Alarm Setting

<!-- block-0919 -->
XCAL notifies critical or promised events with visible or audible alarm. Alarm Setting configures call events to be notified and corresponding sound and icon per mobile port.



<!-- block-0920 -->
'Alarm Setting' 화면을 보여주며, Mobile1부터 Mobile6까지의 Event 목록을 나타내며, 각 Event의 Name, Icon, Continuous, Count, Wave File Path 등을 포함하고 있습니다. 'Setup Fail', 'Traffic Fail', 'Call Drop', 'Pending', 'Timeout', 'End By C.P.', 'End By Mobile Release', 'Idle', 'Error', 'Congestion', 'No Service', 'No



<!-- sec-0207 -->
## Alarm Setting

<!-- block-0921 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-0922 -->
| Item | Description |
|---|---|
| User Defined Para. | Notify the event alarms along with RF parameter in the corresponding event time. |
| Apply All | Apply the event selection to all the other mobiles. |
| Load | Import existing alarm setting in *.ini format. |
| Save | Export the current alarm setting in *.ini format. |



<!-- sec-0208 block-0927 -->
## Event

<!-- block-0928 -->
Event tab selects the checkbox of the events and XCAL notifies alarm when the selected events are encountered.



<!-- block-0929 -->
'Alarm Setting' 창을 보여주며, Mobile1 탭에서 'Setup Fail'가 체크되어 있고, Wave File Path는 'C:\Program Files (x86)\Accuver\XCA'로 표시되어 있습니다. 다른 알림은 'Traffic Fail', 'Call Drop', 'Pending', 'Timeout', 'End By C.P.', 'End By Mobile Release', 'Idle', 'Error', 'Cong



<!-- sec-0210 block-0930 -->
## User Event

<!-- block-0931 -->
The User Event tab configures events as user desires and notifies alarm when the short cut key configured per user event is pressed in the keyboard during test.



<!-- block-0936 -->
'Alarm Setting' 창을 보여주며, 'User Event' 탭이 활성화되어 있습니다. 'Event1'부터 'Event9'까지의 이벤트 목록이 표시되며, 각 이벤트의 이름, 아이콘, 'User Event' 타입, 그리고 'Shortcut'가 'Ctrl + 1'부터 'Ctrl + 9'까지 순서대로 있습니다. 'Event1'



<!-- sec-0212 -->
## User Event

<!-- block-0937 -->
| Item | Description |
|---|---|
| Name | Show event name.<br>Right-click and select [Event Color Setting] to change event color. |
| Icon | Show icon of the corresponding event. When the event is alarms, XCAL notifies with the icon.<br>Double-click the icon to change. |
| User Event | Click and edit user event name. |
| Short Cut | Show short cut key.<br>When user presses the short cut key on the keyboard, corresponding event is encountered along with the configured event name and icon. |



<!-- sec-0213 block-0938 -->
## Signaling

<!-- block-0939 -->
Signaling tab selects specific single or multiple signaling messages (sequentially FOR multiple messages) and notifies with visible and audible alarm when the selected messages is incoming. Only one alarm alias can be applied for one mobile.



<!-- block-0944 -->
'Alarm Setting' 창을 보여주며, 'Mobile3' 탭에서 'test3'와 'Signaling'이 선택되어 있습니다. 'Message List'에는 'CDMA', 'EVDO', 'WCDMA', 'GSM(RR)', 'LTE', 'NB-IoT', 'NAS', '5G', '5GNR', '5GNR NAS', 'SIP' 등이 나열되어



<!-- sec-0215 -->
## Signaling

<!-- block-0945 -->
Item Description Alias List Save the messages in Message List to re-use in Monitoring Message List. Message List Select messages to monitor. Duration (s) Configure time in second unit, and XCAL notifies with alarm when the selected messages are incoming for the configured time. Delete all selected message in the list. Delete the selected message in the list. File Path Import sound source to ring. Alias Name Input Event Alias name. New Input new Alias name. Add/Edit Add or edit message list added in Monitoring Message List. Delete Delete the selected Alias.



<!-- sec-0216 block-0950 -->
## RF Parameter

<!-- block-0951 -->
The RF Parameter tab configures condition per RF parameter and notifies with visible and audible alarm when the RF parameter satisfies the configured condition. Critical RF parameters such as Pilot Pollution, Coverage Problem, Low Throughput, and others can be notified.



<!-- block-0952 -->
'Alarm Setting' 창을 보여주며, 'RF Parameter' 탭이 활성화되어 있습니다. Alias List에는 'RFTEST_OC'와 'RFTEST_SS'가 선택되어 있고, Message List에는 'Mediatek', 'WCDMA Mediatek', 'LTE Mediatek(MAPI)', 'w/WiFi' 등이 포함되어 있습니다. Alias List의 No 1은 'Samsung\\LTE-S



<!-- sec-0218 -->
## RF Parameter

<!-- block-0953 -->
| Item | Description |
|---|---|
| Alias List | Save the messages in Message List to re-use in Monitoring Message List. |
| Message List | Select messages to monitor. |
| Selected Parameter | Display the selected messages from the list and configure the condition. |
| Duration (s) | Configure time in second unit, and XCAL notifies with alarm when the selected messages are incoming for the configured time. |
|  | Delete all selected messages in the list. |
|  | Delete the selected message in the list. |
| File Path | Import sound source to ring. |
| Alias Name | Input Event Alias name. |
| New | Input new Alias name. |
| Add/Edit | Add or edit message list added in Monitoring Message List. |
| Delete | Delete the selected Alias. |



<!-- sec-0219 -->
## RF Parameter

<!-- block-0958 -->
Item Description Add/Edit Add or edit message list added in Monitoring Message List. Delete Delete the selected Alias.

<!-- block-0959 -->
Color Setting

<!-- block-0960 -->
## Set the colors of messages, or

<!-- block-0961 -->
## colors of Titles font, frames,

<!-- block-0962 -->
## background on Table, Graph,

<!-- block-0963 -->
Window.



<!-- block-0964 -->
'Mobile Messages', 'LTEMessages', 'NB-IoTMessages', 'SIPMessages', '5GMessages', '5GNRMessages'과 'Outline'를 포함하고 있습니다.



<!-- sec-0221 -->
## RF Parameter

<!-- block-0969 -->
Cellsite Color Setting

<!-- block-0970 -->
## Set the color of each Cell ID. This

<!-- block-0971 -->
## color is useful for comparing cells

<!-- block-0972 -->
in Cell Measurement window.



<!-- block-0973 -->
LTE 네ighbอร(Call SGRAPD)데이터와 SERVING CELL MEASUREMENT 데이터를 나타내며, 좌측은 3606, 3723, 3845 등 셀의 정보를 보여주고, 우측은 PCellID 395의 P(FIXED) 모드, T, 4.7GHz, 1775



<!-- sec-0223 -->
## RF Parameter

<!-- block-0974 -->
Double-click each cell number to

<!-- block-0975 -->
set the color. Press the Default

<!-- block-0976 -->
## button to set the colors in default.



<!-- sec-0224 -->
## RF Parameter

<!-- block-0981 -->
Key Setting

<!-- block-0982 -->
## You can set shortcuts for

<!-- block-0983 -->
## frequently used Menu items.



<!-- block-0984 -->
'Save As...' 'Load...' 'OK' 'Cancel' 버튼들이 보이는 파일 메뉴입니다.



<!-- sec-0226 -->
## RF Parameter

<!-- block-0985 -->
| Item | Description |
|---|---|
| Press new shortcut | Enter the key to be used as a shortcut key. |
| Assign | Assigns the entered shortcut key. |
| Reset | Reset saved shortcut keys setting. |
| Save as… | Saves the current key setting as a *.key format file. |
| Load… | Load the saved *.key file. |



<!-- sec-0227 block-0986 -->
## RF Condition Autocall Setting

<!-- block-0987 -->
[No Coverage] event is declared when satisfying the configured RF condition.

<!-- block-0988 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0228 -->
## RF Condition Autocall Setting

<!-- block-0993 -->
| Item | Description |
|---|---|
| Add/Edit | Add or edit the configured RF condition in the alias list. |
| Del | Delete the configured RF Condition in the alias list. |
| Decide No coverage in Idle period | Declare No Coverage event in Idle status when the configured RF condition is satisfied. |
| Decide No coverage in whole Autocall period | Declare No Coverage event during the Autocall when the configured RF condition is satisfied. |
| Duration(s) | Declare No Coverage event when the condition is kept for the configured time. |
| Parameter | Double-click parameter in the parameter tree and the selected parameter is listed up in the condition table at the bottom, configure condition per parameter by clicking the condition combo buttons. |
|  | Delete all the selected parameters in the condition table. |
|  | Delete the selected parameters in the condition table. |

<!-- block-0994 -->
UAC Alarm Setting

<!-- block-0998 -->
Alarm occurs when User Account

<!-- block-0999 -->
Control is not selected. The alarm

<!-- block-0995 -->
## can be turned off in UAC Alarm



<!-- sec-0229 -->
## RF Condition Autocall Setting

<!-- block-1002 -->
## Setting. Recommended uncheck

<!-- block-1003 -->
the alarm.

<!-- block-1004 -->
Airplane Mode(ESP)

<!-- block-1005 -->
## Turn on/off Airplane mode of or

<!-- block-1006 -->
## reboot the selected device (Mobile

<!-- block-1007 -->
Reset).



<!-- block-1008 -->
'1~4'에 LTE IK/CK OK SIP OK, 'LTE IK/CK OK SIP OK'에 U IK/CK OK SIP OK, 'None'에 None, 'None'에 None을 나타내며, 'LTE IK/CK OK SIP OK'과 'U IK/CK OK SIP OK'은 노란색으로 표시되어 있습니다.



<!-- sec-0231 -->
## RF Condition Autocall Setting

<!-- block-1013 -->
Android GPS Setting

<!-- block-1014 -->
## Set Mobile GPS(Android).

<!-- block-1015 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- block-1016 -->
네 개의 칸에 '1～4'와 '5～6'의 번호가 나열되어 있으며, '1～4'의 첫 번째 칸에 'M1:SM-A546E(A)'가, 두 번째 칸에 'M2:SM-A057F'가, 세 번째 칸에 'M3'이, 네 번째 칸에 '



<!-- sec-0233 -->
## RF Condition Autocall Setting

<!-- block-1017 -->
| Item | Description |
|---|---|
| 1~6 | The interfaced devices to XCAL are displayed. Select a device to use GPS. |
|  | Refresh for the status of interfaced device. |
| Default(1st) | Select the first device’s GPS as default. |



<!-- sec-0234 -->
## RF Condition Autocall Setting

<!-- block-1022 -->
IP Packet Preference

<!-- block-1023 -->
| Item | Description |
|---|---|
| Protocol Preference | Decrypt the encrypted packets and configure the parsing option of RTP. |
| Decode As | Decode UDP or TCP port as the selected Protocol. |
| Manual Capture Setting(Size) | Set the packet length saved in the log to be captured when capturing IP packet from Modem or Ethernet manually. |
| Mobile IP Packet parsing | Configure message parsing for packet messages in PPP frame (Mobile packet) message window. |



<!-- sec-0235 block-1024 -->
## Protocol Preference

<!-- block-1025 -->
Protocol Preference configures RTP parsing option and decrypts the encrypted SIP packets.



<!-- sec-0236 block-1026 -->
## AMR

<!-- block-1027 -->
AMR tab configures decoding option for Adaptive Multi-Rate Codec.



<!-- block-1028 -->
'Protocol Preference' 창의 'AMR' 탭을 보여주며, 'AMR (Adaptive Multi-Rate)'에 대한 설정을 나타내며, 'Type of AMR encoding of the payload'가 'RFC3267octecaligned'이고, 'The AMR Mode'가 'WidebandAMR'로 설정되어 있습니다.



<!-- sec-0238 -->
## AMR

<!-- block-1029 -->
| Item | Description |
|---|---|
| Type of AMR encoding of the payload | Select a desired specification. |
| The AMR Mode | Select an AMR mode which corresponds to AMR Codec mode. |



<!-- sec-0239 block-1030 -->
## ESP

<!-- block-1031 -->
ESP tab configures to encrypt ESP.



<!-- block-1036 -->
'Protocol Preference' 창의 ESP 탭을 보여, ESP(Encapsulation Security Payload)에 대한 설정을 나타내며, 'Attempt to detect/decode NULL encrypted ESP Payloads', 'Attempt to detect/decode encrypted ESP Payloads', 'Attempt to Check ESP Authentication' 세 가지 옵션을 선택할 수 있습니다. 버튼은 'OK', 'Apply', 'Cancel'로, 'AMR', 'ESP Detail Setting',



<!-- sec-0241 -->
## ESP

<!-- block-1037 -->
| Item | Description |
|---|---|
| Attempt to Detect/Decode NULL Encrypted ESP Payloads | Decrypt packet. This method supposes that packet is encrypted based on NULL algorithm and using 12 bytes as like hmac-sha1-96 / hmac-sha256 / hmac-md5-96 for authentication. This method is applied to the packets of No Authentication. |
| Attempt to Detect/Decode Encrypted ESP Payloads | Activate security connection. Once IPsec ESP packet is caught by Security Association (Source/Destination/SPI), it is decrypted by using designated encryption and encryption key related to authentication algorithm. This process is repeated periodically. |
| Attempt to Check ESP Authentication | Verify authentication by using authentication key related to the designated authentication algorithm once IPsec ESP packet is caught by Security Association (Source/Destination/SPI). |



<!-- sec-0242 block-1038 -->
## ESP Detail Setting

<!-- block-1039 -->
SP Detail Setting selects test UE to encrypt and detects key values to decode the encrypted packet by on or off airplane mode of the selected test UE.



<!-- block-1044 -->
'Protocol Preference' 화면을 보여주며, ESP Detail Setting 탭이 활성화되어 있습니다. 1~4, 5~6 번의 패킷은 M1(Packet), M2(Packet), M3(Packet), M4(Packet)로 분류되어 있으며, M1 패킷의 ESP As Edit 정보가 표시됩니다. 프로토콜은 IPv6, 원격 IP 주



<!-- sec-0244 -->
## ESP Detail Setting

<!-- block-1052 -->
Item

<!-- block-1053 -->
Description

<!-- block-1045 -->
Mobile#

<!-- block-1046 -->
Select mobile columns to configure ESP setting.



<!-- sec-0245 block-1047 -->
## Common

<!-- block-1048 -->
[Airplane]: Set airplane mode on or off.

<!-- block-1049 -->
[Mobile Reset]: Click this button to transmit the command for mobile reset.



<!-- sec-0246 -->
## Common

<!-- block-1056 -->
[Export MDN]: Detect phone number from SIP message and save in *.txt format.



<!-- sec-0247 block-1057 -->
## M1

<!-- block-1058 -->
[ESP As Edit]

<!-- block-1059 -->
[Protocol]: Select protocol applied for the test UE.

<!-- block-1060 -->
[Src IP]: Input IP of departure.

<!-- block-1061 -->
[Dest IP]: Input IP of destination.

<!-- block-1062 -->
[SPI]: Security Parameter Index.

<!-- block-1063 -->
[Encryption]: Select an encryption algorithm.

<!-- block-1064 -->
[Encryption Key]: Input key value for encryption.



<!-- sec-0248 -->
## M1

<!-- block-1069 -->
[Authentication]: Select an authentication algorithm.

<!-- block-1070 -->
[Authentication Key]: Input authentication key value of VYTL.

<!-- block-1071 -->
[VoLTE Call Flow]

<!-- block-1072 -->
[Automatic]: If this option is selected and [Mobile Alias] is changed, [VoLTE Call Flow] is

<!-- block-1073 -->
automatically changed to [Captured Packet Message].

<!-- block-1074 -->
[Captured Packet Message]: Detect packet message by decoding.

<!-- block-1075 -->
- [Qualcomm IMS Message]: Detect IMS message by decoding.



<!-- sec-0249 block-1080 -->
## Decode As

<!-- block-1081 -->
Decode UDP or TCP port as the selected Protocol.



<!-- block-1082 -->
'Decode As' 창을 보여주며, 'Transport Layer'가 'TCF'로 선택되어 있고, 'Port Number'는 비어있으며, 'Decode as Port Number'가 'SIP(5060)'로 설정되어 '5060'이 입력되어 있습니다. 'Transport Layer' 열의 'Input Port'와 'Decode as Port'는 비어있으며, 'Add', 'Delete



<!-- sec-0251 -->
## Decode As

<!-- block-1083 -->
| Item | Description |
|---|---|
| Transport Layer | TCP or UDP |
| Port Number | TCP or UDP Port number to decode from. |
| Decode as Port Number | Port number to decode to. |
| Input Port | Port Number |
| Add | The Port number decoded as the configuration in Decode as port number and it is displayed in the list when adding the decode setting |
| Delete | Delete the setting |



<!-- sec-0252 block-1084 -->
## Manual Capture Setting(Size)

<!-- block-1085 -->
Set the packet length saved in the log to be captured when capturing IP packet from Modem or Ethernet manually.



<!-- block-1086 -->
'Manual Capture Setting (Size)' 창을 보여, 'Limited Packet Size'와 'Logging Packet Message' 옵션을 활성화하고 있습니다. 'Limited Packet Size'는 'All Port'에 '200 Byte (100 ~ 1500 Byte)'를 설정하고, 'Logging Packet Message'에서는 'IP Download Throughput Threshold'와 'IP Upload Throughput Threshold'가 'All' bps



<!-- sec-0254 -->
## Manual Capture Setting(Size)

<!-- block-1091 -->
| Item | Description |
|---|---|
| Limited Packet Size | Set the maximum Packet Size to be captured. |
| Logging Packet Message | IP Download Throughput Threshold: Save packet messages separately if it is higher than the configured DL throughput.<br>IP Upload Throughput Threshold: Save packet messages separately if it is higher than the configured UL throughput |



<!-- sec-0255 block-1092 -->
## Mobile IP Packet Parsing Setting

<!-- block-1093 -->
Mobile IP packet parsing setting used for parsing packet messages displayed in PPP frame (Mobile Packet) message window. Select Mobiles and click On or Off button



<!-- block-1094 -->
'Mobile IP Packet parsing Setting' 설정 창을 보여주며, 1~4과 5~6의 모바일 설정이 모두 'On(开启)' 상태입니다. 버튼에는 'Select All', 'On', 'Off', 'OK', 'Cancel'가 있습니다.



<!-- sec-0257 -->
## Mobile IP Packet Parsing Setting

<!-- block-1095 -->
Device Control



<!-- sec-0258 block-1096 -->
## Device Control includes the

<!-- block-1097 -->
## windows related to the features

<!-- block-1100 -->
controlling test UE.



<!-- sec-0259 -->
## Device Control includes the

<!-- block-1103 -->
| Item | Description |
|---|---|
| AT Command | Transmit AT command to the device. |
| QMICM Command | Transmit QMICM Command to Qualcomm device. |
| ADB Command | Transmit ADB Command to the device. |
| ADB Device Controller | Display and control the device screen via ADB Command in real-time. |
| Logcat View | Display Logcat of the device. |
| Mobile Key Mapping | Control Qualcomm device via Key press command of Qualcomm. |
| Android Scenario Editor | Create/Edit a scenario for ADB Script Autocall |



<!-- sec-0260 block-1104 -->
## AT Command

<!-- block-1105 -->
Control the device by transmitting AT Command to the device.



<!-- block-1106 -->
'AT Command (Mobile1)' 창을 보여주며, 3GPP Attach/Desch, 3GPP Information, 3GPP PLMN Search, Bandich, Samsung, Quenta, Neul, Remo 등 다양한 기능을 지원하는 모바일 장치의 AT 명령 창입니다. 'Power ON/OFF', 'Attach/ Detach', 'Activated/Deactivated' 등의 옵션



<!-- sec-0262 block-1107 -->
## QMICM Command

<!-- block-1108 -->
QMICM Command transmits QMICM commands to the test UE.



<!-- block-1113 -->
'QMCM Command (Mobile1)' 창을 보여주며, Module1 [M1]의 NETWORK ENTRY 메뉴에서 ATTACK?, DETACH?, STOP NETvWORK?, PROFILE LIST 버튼을 포함하고 있습니다. 'ATTACK?', 'NETWORK?', 'START NETvWORK?', 'STOP NETvWORK?', 'Profile List' 버튼이 표시되어 있으며, 'JPAN/[ ]', 'IP/Pat IPv4',



<!-- sec-0264 -->
## QMICM Command

<!-- block-1114 -->
| Item | Description |  |
|---|---|---|
| Mobile tab | Configure per mobile port tab. |  |
| Command | Network Entry tab | [ATTACH?]: Display Attach & Detach information.<br>[ATTACH]: Attach the selected test UE to network.<br>[DETACH]: Detach the selected test UE from network.<br>[START NETWORK]: Connect the selected test UE to network.<br>[STOP NETWORK]: Disconnect the selected test UE from network.<br>[Profile List]: Import APN list.<br>[APN]: Select the destination APN for data communication by connecting the test UE to network.<br>[IP Pref]: Select the IP Perf of Site for data communication by connecting the test UE to network.<br>[Profile]: Select appropriate Profile of Site for data communication by connecting the test UE to network. |



<!-- sec-0265 -->
## QMICM Command

<!-- block-1119 -->
| Item | Description |  |
|---|---|---|
|  | Tech Select tab | [Technology]: Select a technology to configure.<br>[MCC]: Select a country code to configure.<br>[MNC]: Select a carrier code to configure. |
|  | REPORT tab | [WDS On/Off]: Set to on or off the network information report. |
| Send All Mobile | Transmit the QMICM command to all mobiles. |  |
| State | Display QMICM command list. |  |
| QMICM Command | Input QMICM command manually. |  |
| Clear | Delete the selected command at the bottom. |  |
| Pause | Pause the selected command at the bottom. |  |
| Date State | Tech | Display the technology of the selected test UE. |
|  | REG/CS/PS/Network | Display the network status of the selected test UE. |



<!-- sec-0266 block-1120 -->
## ADB Command

<!-- block-1121 -->
ADB Command transfers ADB Command to the smartphone test UE in Android OS.



<!-- block-1122 -->
'4A4B Command (Mobile1)' 창을 보여주며, 'Mobile1 (M1)' 탭이 활성화되어 있습니다. 'Dial Number' 입력란, 'Call', 'Dial', 'Send', 'End', 'Home', 'Headset Hook' 버튼, 'ADB Command' 부분에 'User_Command'가 선택되어 있으며, 'Sends with ADB Device Name' 체크



<!-- sec-0268 -->
## ADB Command

<!-- block-1127 -->
| Item | Description |
|---|---|
| Mobile tab | Configure per mobile port tab. |
| Flight Mode tab | Activate or deactivate flight mode by using ADB command. |
| Mobile Volume Control tab | Control the volume of the selected test UE. |
| Power Off control | Transmit the command to turn off the device. |
| Wi-Fi On/Off | Transmit the command to turn on/off Wi-Fi of the device. |
| Command | Save the command used before. |
| ADB Command | Input ADB command manually. |
| OK | Transmit the ADB command. |
| Mobile Reset | Transmit the Mobile Reset command to the test UE. |
| Send with ADB Device Name | Transmit ADB command together with the ADB name of the selected test UE. |
| Send All Mobile | Transmit ADB command to all test UEs. |
| Clear | Delete the selected message at the bottom. |
| Pause | Pause the selected message at the bottom. |
| Terminate | Transmit the command to kill the adb.exe not in use. |
| Screen Capture | Capture the screen of the test UE. |
| Request/Response | Display the configured command and corresponding response. |



<!-- sec-0269 block-1128 -->
## ADB Device Controller

<!-- block-1129 -->
The interface device can be controlled remotely by ADB Command. The Mobile number is displayed along the window name.



<!-- block-1134 -->
ADB Device Controller (Mobile1)에 XCAL-Smart v04.24.36 [ADB Mode] (M001)이 연결되어 있으며, 모델은 SM-A546E, 전기 283mA, 현재 저장공간 212.328MB, 모바일넷 5G NR입니다. 모바일 정보는 전화번호 918591236



<!-- sec-0271 -->
## ADB Device Controller

<!-- block-1135 -->
| Item | Description |
|---|---|
| Mobile 1~4 | Select a terminal to control. |
|  | Control the terminal screen in the streaming state. |
|  | Capture the terminal screen. |
|  | Set the port used for streaming |
|  | Set device screen in horizontal mode |
|  | Set device screen in vertical mode |
|  | Return to the previous step. (Back) |



<!-- sec-0272 -->
## ADB Device Controller

<!-- block-1140 -->
|  | Menu screens move. |
|---|---|
|  | Operates Home Key. |

<!-- block-1141 -->
Logcat View

<!-- block-1142 -->
Collect Logcat of the device.



<!-- block-1143 -->
'Logcat View (Mobile1)' 창을 보여주며, '918591236079 (H1)'와 '918591215530 (M2)' 두 로그를 선택하고 있습니다. 'Clear', 'Pause', 'Detail', 'Start', 'Save Logcat', 'Send All Mobile' 버튼이 표시되어 있으며, 'Viewer Filter



<!-- sec-0274 -->
## ADB Device Controller

<!-- block-1144 -->
| Item | Description |
|---|---|
| Clear | Clear all Logcat loaded. |
| Pause | Pause collecting Logcat. |
| Start | Start to collect Logcat. |
| Terminate | Terminate to collect Logcat. |
| Save Logcat | Save Logcat collected. |
| Send All Mobile | Send all actions to send Mobiles. |
| Viewer Filter | Select the Logcat type to load such as Level, PID, TID, or etc. |
| Command Filter | Select the Logcat type to collect such as Command type, level, or etc. |
| App Filter | Collect Logcat offered by an App such as Skype, Hangout, Facebook. |



<!-- sec-0275 block-1149 -->
## Mobile Key Mapping

<!-- block-1150 -->
Control Qualcomm device via Key press command of Qualcomm.



<!-- block-1151 -->
'Mobile KeyMapping' 창을 보여주며, 포트 선택, 클리 키 매핑, 키 매핑 저장 버튼, 모바일 설정, 기본 모델, 키 패드 타입, 입력 지연, TOP LEFT, TOP RIGHT, LEFT, CENTER, RIGHT, DOWN, UP, CENTER, RIGHT,DOWN, SEND, Cancel, End, 1, 2, 3, 4



<!-- sec-0277 block-1152 -->
## Android Scenario Editor

<!-- block-1153 -->
Android Scenario Editor configures, previews and simulates ADB call scenarios using ADB command when test UE type is smartphone in Android OS. By simply selecting action types (Tap, Key Event, Text, etc.) in the combo box and tapping the particular position on the actual screen, the step-by-step onscreen actions for a call test are configured while monitoring and simulating in the captured actual screen of the test UE.



<!-- block-1154 -->
'AndroidScenarioEdit' 창을 보여주며, 'Scenario Alias'가 'open gallery'이고 'test1'으로 설정되어 있습니다. 'Sample Scenario'가 '<NONE>'로 선택되어 있고, 'Device'를 선택하고 'Refresh' 버튼을 누르고 있습니다. 'Scenario Editor'에는 'Num', 'Enable', 'Event', 'Control', 'Delay(Sec)', 'Parameter', 'Landscape', 'Des



<!-- sec-0279 -->
## Android Scenario Editor

<!-- block-1158 -->
Scenario Alias

<!-- block-1155 -->
Scenario Alias lists all configured ADB scenarios. This scenario alias can be re-used, added, edited, or deleted.



<!-- block-1161 -->
'Scenario Alias'에 Daum, Naver, Naver_install, WhatsApp_CallEnd이라는 항목이 있습니다.



<!-- sec-0281 block-1162 -->
## Sample Scenario

<!-- block-1163 -->
Sample Scenarios are offered in default in XCAL. Users can use Sample scenario itself or edit.



<!-- block-1164 -->
"Sample Scenario" 라는 탭 아래에 "Select" 항목이 "<NONE>"로 설정되어 있으며, "Refresh" 버튼이 보입니다.



<!-- sec-0283 block-1165 -->
## Script Editor

<!-- block-1166 -->
Script Editor tab configures an ADB script call scenario. Users can check if the scenario properly runs with the OK button. Users can also test the whole scenario with the Play button on the lower left corner.



<!-- block-1167 -->
Script Editor와 KeyMapping 창이 보이는 이미지입니다. Num 1이 Tap 이벤트로 설정되어 있으며, Play 버튼이 있습니다. KeyMapping 부분에서는 Swipe와 Tap은 Custom Parameter로 shell am monitor과 21,20,30,72가 있습니다. Home은 PlayStore Connect, Back은 App Uninstall, Key 66은 Wait Time, APP은 Image Transfer, 71.45가 있습니다



<!-- sec-0285 block-1168 -->
## Special Option

<!-- block-1169 -->
Special Option tab configures ADB script scenario options for customized applications.



<!-- sec-0286 block-1174 -->
## BTV

<!-- block-1175 -->
Configure not to pop up screen, screen resolution (SD, HD, Full HD), and others.



<!-- block-1176 -->
'Script Editor' 탭에서 'BTV' 셀렉트 편집기의 'Play Store' 탭을 보여, 'Close Popup Up Window' 부분에 'Check Do not show today'와 'Check Close Button'의 좌표값이 표시되어 있으며, 'First Quality Change' 부분에 'Quality Menu'와 'Touch Retry Delay'가 설정되어 있습니다. 'First Quality Change' 체



<!-- sec-0288 block-1177 -->
## Play Store

<!-- block-1178 -->
Configure to cancel download and retry Connection when download is not completed within Traffic Time to prevent errors encountered for further script actions.



<!-- block-1179 -->
'Script Editor' 탭에서 'Special Option' 셀렉트가 활성화되어 있으며, 'BTV'와 'Play Store' 두 탭 중 'Play Store' 탭이 선택되어 있습니다. 'Cancel Download'에 '93.42,23.95'가 표시되고, 'Retry Connection' 부분에서는 'Position 50.00,55.00'과 '



<!-- sec-0290 block-1180 -->
## Device

<!-- block-1181 -->
To bring the actual screen capture, test UE should be synced by clicking the combo box of Device. Device lists up the test UE which are currently synced to mobile port. Once an appropriate test UE is selected and synced, screen capture appears in the Screenshot field at the right.

<!-- block-1182 -->
Select a test UE which is currently synced to the mobile port to capture screens in real time.



<!-- block-1183 -->
Device Select dropdown menu with a button labeled "Refresh" on the right side.



<!-- sec-0292 block-1184 -->
## Screenshot/Streaming

<!-- block-1185 -->
The screenshot field at the right displays the captured actual screenshot of the test UE selected in Device. The Streaming button starts live streaming of test UE selected in Device.



<!-- block-1190 -->
'X:Y', 'OK', 'Screen Capture', 'Streaming' 버튼과 'Screenshot'이라는 단어가 표시되어 있습니다. 사진에는 산이 있는 배경이 있습니다.



<!-- sec-0294 block-1191 -->
## Save All Settings

<!-- block-1192 -->
Save All Settings saves the configured setting in *.set format.



<!-- sec-0295 block-1193 -->
## Load All Settings

<!-- block-1194 -->
Load All Settings imports existing settings in *.set format. The existing setting file can be shared between the same product series.



<!-- sec-0296 block-1199 -->
## Statistics/Status

<!-- block-1200 -->
Statistics/Status menu monitors statistical data and status during test in real

<!-- block-1201 -->
time.

<!-- block-1202 -->
| Menu | Description |
|---|---|
| Call Statistics (Current Scenario) | Display the monitoring data of call scenario which is currently in progress in real time. |
| Call Statistics (All Scenario) | Display the monitoring data of all call scenarios. |
| Reservation Statistics | Display Autocall measurement reservation information. |
| Port Setting Status | Monitor the status of test UE connection per mobile port. |
| Unified Events | Display various types of Event message such as Handover Event, Call Event, etc. |
| Throughput Info | Display all throughput information. |
| Logging Info | Display detailed information of log file. |
| Communication Statistics | Display packet CRC error in statistics. |
| Network Information | Display the network information from Ethernet adapter interfaced such as the allocated IP address. |
| HTTP ScreenShot | Display the HTTP screen when measuring data |



<!-- sec-0297 -->
## Statistics/Status

<!-- block-1207 -->
Call Statistics (Current Scenario)

<!-- block-1208 -->
## Call Statistics (Current Scenario)

<!-- block-1209 -->
## window displays major call

<!-- block-1214 -->
information including overall call

<!-- block-1215 -->
statistics, average throughput of

<!-- block-1210 -->
all test UE for the current call

<!-- block-1211 -->
scenario in progress. Detailed call

<!-- block-1216 -->
statistics (including detailed fail

<!-- block-1217 -->
reason etc.), call procedure, call



<!-- sec-0298 -->
## Statistics/Status

<!-- block-1220 -->
## information (Setup Time, Traffic

<!-- block-1221 -->
## Time, IP address etc.) per test

<!-- block-1222 -->
UE are displayed.

<!-- block-1223 -->
## Call Statistics (Current Scenario)

<!-- block-1224 -->
## window is provided with the two

<!-- block-1225 -->
## tabs of All Info for overall

<!-- block-1226 -->
## information of all test UE and

<!-- block-1227 -->
## Detail Info for the information



<!-- sec-0299 -->
## Statistics/Status

<!-- block-1232 -->
## per test UE at the top of the

<!-- block-1233 -->
window.



<!-- sec-0300 block-1234 -->
## Voice Call All Info

<!-- block-1235 -->
For voice call test, All Info tab displays overall voice call statistics, procedure, call information of all test UE.

<!-- block-1236 -->
Item Description Interface Display the AutoCall scenario alias name configured in [Mobile Alias Setting]. Phone Info Display the test UE information ([Chip Type] and [Phone Model)). Scenario Name Display the call scenario name which is currently in progress.



<!-- sec-0301 -->
## Voice Call All Info

<!-- block-1241 -->
Item Description Total Display the number of calls progressed/Total number of AutoCall test Success Display the number of Success call. Setup Fail Display the number of calls failing the radio link setup while call setup process. Drop Display the number of Drop Call. Drop Call is declared when call is stopped due to disconnected network condition (Air Drop) or FTP server issue (Server Drop) End By C.P Display the number of calls released by the opposite mobile after voice call Traffic is opened. End By M.R Display the number calls released by itself after voice call Traffic is opened. For CDMA: Display the number calls that the page response message Idle is not received from the opposite mobile for voice incoming call test. For WCDMA: Display the number of calls that rrc Connection Request message is not received from the opposite mobile for voice incoming call test. Error Display the number of calls that are unable to process call test due to interface issue. Time Display Idle time/Setup time/Traffic setup time/Traffic time. Work Type Display the call type of the current call in the progress. Progress Display the progression of the current call as percentage. Current State Display the status of the current call in the progress. Call Result Display call result declared based on the declaration condition. Cause Display the reason of the corresponding call result. Total Time Display call total time.



<!-- sec-0302 block-1242 -->
## Data Call All Info (FTP, PPP, Ping, HTTP)

<!-- block-1243 -->
For data call (FTP, PPP, Ping, HTTP) test, All Info tab displays overall data call statistics, procedure, call information of all test UE.



<!-- sec-0303 -->
## Data Call All Info (FTP, PPP, Ping, HTTP)

<!-- block-1248 -->
| Item | Description |
|---|---|
| Interface | Display the AutoCall scenario alias name configured in [Mobile Alias Setting]. |
| Phone Info | Display the test UE information ([Chip Type] and [Phone Model)). |
| Scenario Name | Display the call scenario name which is currently in progress. |
| Total | Display the number of calls progressed/Total number of AutoCall test |
| Success | Display the number of Success call. |
| Setup Fail | Display the number of calls failing the radio link setup while call setup process. |
| Traffic Fail | Display the number of calls that are not completely ended after Traffic is opened. |
| Drop | Display the number of Drop Call. Drop Call is declared when call is stopped due to disconnected network condition (Air Drop) or FTP server issue (Server Drop) |
| Pending | Display the number of Pending. Pending is declared when throughput is sustained under the configured [Threshold] for the configured [Interval] time after [Start Time] is passed away from the Traffic Start.<br>The declaration condition for Pending event is configured in [AutoCall Setup] – [FTP] tab. |
| Time Out | Display the number of Time Out. Time Out is declared when download/upload is unable to finish during the configured Traffic Time and call is ended. |



<!-- sec-0304 -->
## Data Call All Info (FTP, PPP, Ping, HTTP)

<!-- block-1253 -->
Item Description and call is ended. Low Throughput Display the number of Low Throughput event. Low Throughput event is declared when the measured throughput is lower than the [Ref. Throughput] configured in Advance setting of Data-FTP NT or XCAL- Smart-FTP NT. End By C.P Display the number of calls released by the opposite mobile after data call Traffic is opened. End By M.R Display the number calls released by itself after data call Traffic is opened. Idle Displayed the number of calls in Idle state. Error Display the number of calls that are unable to process call test due



<!-- sec-0305 -->
## Data Call All Info (FTP, PPP, Ping, HTTP)

<!-- block-1258 -->
Item Description to interface issue. Time Display Idle time/Setup time/Traffic setup time/Traffic time. Mobile Reset Display the number of Mobile Reset. Display Air Time/Core Time/Server Time. Setup(A/C/S) CDMA - Air Time: ATDT ~ LCP Start (Traffic) - Core Time: LCP Start (Traffic) ~ IPCP End - Server Time: FTP Connecting ~ FTP Load CMD WCDMA - Air Time: ATDT ~ RRC Connection Complete - Core Time: RRC Connection Complete ~ Activate PDP Context Accept - Server Time: FTP Connection ~ FTP Load CMD GSM - Air Time: ATDT ~ PDP Context Request - Core Time: Activate PDP Context Request ~ - Activate PDP Context Accept - Server Time: FTP Connection ~ FTP Load CMD Current Display throughput of the current call in the progress. Avr Time (Kbps) Display total received byte of calls completed up to now * 8/total FTP time of calls completed up to now. Avr Call (Kbps) Display total throughput of calls completed up to now/number of calls completed up to now. Work Type Display the call type of the current call in the progress. Work Info1 FTP: During FTP download/upload test, display FTP server address. After Traffic is opened, display total byte of the selected file. Ping: During Ping test, display the configured Count to test. During TraceRT test for data call, display the current TTL Count.



<!-- sec-0306 -->
## Data Call All Info (FTP, PPP, Ping, HTTP)

<!-- block-1263 -->
| Item | Description |
|---|---|
| Work Info2 | FTP: During FTP download/upload test, display the selected file name. After Traffic is opened, display total byte received up to now.<br>Ping: During Ping/TraceRT test for data call, display the destination address. |
| Progress | Display the progression of the current call as percentage. |
| Current State | Display the status of the current call in the progress. |
| Call Result | Display call result declared based on the declaration condition. |
| Cause | Display the reason of the corresponding call result. |
| Total Time | Display call total time. |



<!-- sec-0307 block-1264 -->
## Detail Info tab (per Mobile#)

<!-- block-1265 -->
The Detail Info tab is provided per Mobile# tabs and displays detailed call statistical information per test UE including call statistics, call procedure, call event information, and others.

<!-- block-1266 -->
Detail Info tab is provided with four detailed fields. Each field is shown or hidden by clicking the corresponding button at the top of the window. At least one field must be opened.



<!-- block-1271 -->
> (그림 — 설명이 없다)



<!-- sec-0309 -->
## Detail Info tab (per Mobile#)

<!-- block-1272 -->
| Button Name | Description |
|---|---|
| Statistics | At the top.<br>Display detailed call statistical information of the current call scenario in progress. For details, see the following [Statistics field] sub-chapter. |
| Call | At the center.<br>Display call result (Start Time, End Time, Result cause, App avg Throughput etc.) of the current call scenario in progress. For details, see the following [Call field] sub-chapter. |
| Detail Message | At the bottom.<br>Display critical call events of the current call scenario in progress in real time. For details, see the following [Detail Message filed] sub-chapter. |
| Auto Scroll | Click this button to automatically move the screen scroll in accordance with the updated measurement data displayed in the window. Latest data is always shown on the top. |
| Font Size | Set the font size of Call, Detail Message. |



<!-- block-1277 -->
Button Name Description



<!-- sec-0311 block-1278 -->
## Statistics

<!-- block-1279 -->
Display detailed call statistical data such as AutoCall Time, Call Summary, Fail Reason, etc.



<!-- block-1280 -->
'FTP Down(ftp) TFTP'의 통신 상태를 나타내며, 'Cell Type' 열에서 'FTTP'가 'Idle' 5 / 5, 'Setup' 0 / 70, 'Traffic Setup' 0 / 30, 'Traffic' 2 / 100로 표시되어 있습니다. 'Total' 열에서는 'Success' 0 (0%), 'Setup Fail'



<!-- sec-0313 -->
## Statistics

<!-- block-1281 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-1282 -->
| Item |  | Description |
|---|---|---|
| AutoCall Setting: Columns in the first line. |  |  |
| Call Type | Display the call type such as Voice, FTP, and others. |  |
| Idle | Display current progress time/total Idle time. Idle time is the time interval between the call end and the call start of the next call. |  |
| Setup | Voice: Display current progress time/total Setup time. Setup time is the time interval before traffic is started and after a call starts is attempted after Idle time is ended.<br>Data: Display current progress time/total Setup time. Setup time is the allowed maximum time before a call is connected to the network after call start is attempted after Idle time is ended. |  |



<!-- sec-0314 -->
## Statistics

<!-- block-1287 -->
Item Description ended. Traffic Setup Display duration from connecting to the FTP site to completion of downloading. If the call is dropped in the middle of the call before the Traffic setup time expires, Drop Call event is declared. Traffic Display the duration from starting traffic to the completion of call. Call Summary: Columns in the second line. Total Display the number of calls progressed/total number of calls for call test. Success Display the number of successful calls for attempted calls. Setup Fail Display the number of calls declared to Setup Fail. Setup Fail is declared when setup for autocall test is failed. Traffic Fail For data calls. Display the number of calls declared to Traffic Fail. Traffic Fail is declared when connection to application layer fails after finishing PPP layer connection. Display the number of Drop Call. Drop Call is declared when call is Drop stopped due to disconnected network condition (Air Drop) or FTP server issue (Server Drop) Air Drop: Call is stopped when mobile network is disconnected. Server Drop: Call is stopped when download/upload is unavailable due to FTP server issue. For data call. Display the number of Pending. Pending is declared Pending when throughput is sustained under the configured [Threshold] for the configured [Interval] time after [Start Time] is passed from the Traffic Start. The declaration condition for Pending event is configured in [AutoCall Setup] – [FTP] tab. Time Out For data call. Display the number of Time Out. Time Out is declared when download/upload is unable to finish during the configured Traffic Time and call is ended. End By C.P. Display the number of calls released by the opposite mobile after voice or data call Traffic is opened. For CDMA: Display the number calls that the page response message Idle



<!-- sec-0315 -->
## Statistics

<!-- block-1292 -->
Origination RRC Connection Request message is not received within Setup Time. RRC Reject RRC Connection Reject message is received within Setup Time instead of receiving RRC Setup Complete message, and Setup Fail is declared. RRC phase After RRC Connection Request message is received within Setup Time, RRC Connection Setup Complete message is not received, and Setup Fail is declared.

<!-- block-1293 -->
| Item |  | Description |
|---|---|---|
| Idle | For CDMA: Display the number calls that the page response message is not received from the opposite mobile for voice incoming call test.<br>For WCDMA: Display the number of calls that RRC Connection Request message is not received from the opposite mobile for voice incoming call test. |  |
| Error | Display the number of calls that are unable to process call test due to interface issue. |  |
| Congestion | Display the number of calls with the opposite mobile being on the phone. |  |
| No Service | Display the number of calls in no service status. |  |
| No Coverage | Display the number of calls declared to No Coverage. |  |
| Mobile Reset | Display the number of re-set mobile. |  |
| Fail Reason: Column in the third and fourth line. These columns display the details of Setup Fail. |  |  |

<!-- block-1294 -->
Voice Call Setup Fail Reason (CDMA)

<!-- block-1295 -->
| Voice Call Setup Fail Reason (CDMA) |  |  |
|---|---|---|
| Origination Fail | Origination is not completely transmitted within Setup Time. |  |
| Channel Assign Fail N | CAM/ECAM is not received after the origination message/page response message is transmitted.<br>CAM: Channel Assignment Message<br>ECAM: Extended Channel Assignment Message<br>N: Number of Origination/Page Response transmission Message |  |
| No Service | Service Connect Message is not received. |  |
| BS Ack Fail | BS Ack is not received after CAM/ECAM message is received. |  |
| Alert Fail | Alert message is not received. |  |
| Connect | Setup Fail is encountered after Alert message is received. |  |

<!-- block-1296 -->
Voice Call Setup Fail Reason (WCDMA)



<!-- sec-0316 -->
## Statistics

<!-- block-1301 -->
Item Description CM Setup phase After Initial Direct Transfer (CM Service request or Paging Response) message is received within Setup Time, Downlink Direct Transfer (Call Proceeding) is not received, and Setup Fail is declared. RAB Failure After the RAB Setup message is received within Setup Time, and once RAB Setup Failure, Connection or Connection Ack message is received, Setup Fail will be declared. RAB Setup phase After the RAB Setup message is received within Setup Time, RAB Setup Complete message is not received, and Setup Fail is declared. Alerting phase After Alert message is received within Setup Time, Connection Acknowledge message is not received, and Setup Fail is declared. This event is declared when [Using Connect Message] is selected for [Call Flow]. Disconnect Disconnect message is received due to Downlink Transfer within Setup Time, and Setup Fail is declared. Registration Failure Routing Update message is received within Setup Time, and Setup Fail is declared. Network Busy Destination mobile is on another phone call. Data Call Setup Fail Reason Fail in Dial RF network connection is failed due to dial-up adapter, mobile set, RF network issue, etc. Fail in LCP LCP negotiation failed due to dial-up adapter or PDSN/SGSN. Fail in Auth Authentication negotiation is failed before Setup Time expires due to wrong user ID and Password for authentication of IWF or PDSN. IPCP negotiation failed due to dial-up adapter or PDSN. Fail in IPCP WCDMA - Origination: There is no Call Setup Status (RRC Connection Request) within Setup Time for WCDMA. - RRC Connection Reject: RRC Connection Reject message is received within Setup Time for WCDMA. - RRC phase Failure: After RRC Connection Request, RRC Connection Setup Complete message is not received within Setup Time for WCDMA.



<!-- sec-0317 -->
## Statistics

<!-- block-1306 -->
Item Description - RAB Failure: RAB Setup Failure message is received within Setup time for WCDMA. - RAB Setup Phase: After Radio Bearer Setup message is received within Setup Time and Radio Bearer Setup Complete message is not received for WCDMA. - Activate PDP Context Reject: Activate PDP Context Reject, Activate Secondary PDP Context Reject, Request PDP Context Activation Reject, etc. is received within Setup Time for WCDMA. - Activate PDP Context Phase: After Activate PDP Context Request is received within Setup Time, Activate PDP Context Accept is not received for WCDMA. Fail in Logon Registration of DNS is failed or is done in the wrong way within Setup Time. Data Call Traffic Fail Reason Connect Fail Failed to connect to FTP Server IP after PPP connection. File Unavailable Failed to find Directory, file name or to receive the file from FTP server. Time out Failed to receive FTP Get CMD in configured FTP Setup Time after PPP connection. Data Call Ping Statistics: Columns in the fifth line. Lost (%) Display lost ping in percentage. Min (ms) Display minimum RTT (Round Trip Time) in total call. Max (ms) Display maximum RTT (Round Trip Time) in total call. Avg (ms) Display average RTT (Round Trip Time) in total call. Hops (min) Display the smallest hop in total call. Hops (max) Display the biggest hop in total call.



<!-- sec-0318 block-1307 -->
## Call

<!-- block-1308 -->
Display call result (Start Time, End Time, Result, cause, work type etc.) of the current call scenario in progress.



<!-- sec-0319 -->
## Call

<!-- block-1313 -->
Item Description Display sequential number to conduct data call test. No Idle Time Display calls idle time. Start Time Display call start time (Call Start after Idle). End Time Display call end time (Call End). Result Display call result. Cause Display reason of the corresponding call result. Scenario Display applied call scenario. Call Type Display call type (Voice, FTP, PPP, Ping, etc.) Work Type Display the call type of the current call in the progress. Throughput Display the speed of download/upload. Info Item Description Common D (Dial Time): ATDT ~ LCP Start (First) L (LCP): LCP Start (Traffic) ~ LCP Complete A (Auth): Auth Start ~ Auth Complete I (IPCP): IPCP Start ~ IPCP End P (PPP): LCP Start (First) ~ IPCP End L (Logon): PPP Logon Start ~ PPP Logon End CDMA FA: Frequency Assignment (Invalid on WCDMA) SID: System Identification number (Invalid on WCDMA) NID: Network Identification number (Invalid on WCDMA) Voice CDMA Setup: Elapsed time to setup radio link WCDMA Setup: Elapsed time to setup radio link RRC: RRC Connection request ~ RRC



<!-- sec-0320 -->
## Call

<!-- block-1318 -->
Item Description Connection Setup Complete CM Setup: CM Service request ~ Call Proceeding RAB: Radio Bearer Setup ~ Radio Bearer Setup Complete RRC No: RRC Connection request Count FTP Setup Setup time for FTP Server Elapsed time for FTP Connection Traffic Elapsed time for traffic Throughput Throughput of FTP application layer Rcv Byte Amount of total received bytes for a call Max Byte Maximum size of file to be received in byte unit for a call IP IP Address assigned to the device Air, Core Air, Core time information Ping Setup Setup time for Ping RTT(Min) Minimum RTT in a call RTT(Max) Maximum RTT in a call RTT(Avg) Average RTT of a call Rcv Number of received pings Lost Number of Pings lost in a call and percentage of lost ping count over total sent ping count in a call IP IP address allocated for mobile Mouse Menu appears when right-clicking in the Call field. Mouse Menu [Export Call Information]: Export the statistical data which is currently shown in *.xls and *.txt format. [Column Setting]: Click this button and [Call Info Setting] window appears. Select desired items to be displayed in [Call Result] field. [Size All Columns to Fit]: Fit window size in accordance with data.



<!-- sec-0321 block-1323 -->
## Detail Message

<!-- block-1324 -->
Display critical call event of the current call in progress in real time.



<!-- block-1325 -->
16:17:06.360 SIP Rx: SIM1-spg2/0.2.100 trying.



<!-- sec-0323 -->
## Detail Message

<!-- block-1326 -->
| Item | Description |
|---|---|
| Time | Display time when the corresponding event is encountered. |
| Status | Display detailed events of call in the progress. |
| Contents | Display detailed information of corresponding events for call in the process.<br>For Vo-LTE call, SIM number is displayed in content list. |



<!-- sec-0324 block-1327 -->
## Auto Scroll

<!-- block-1328 -->
The scroll moves along with the latest message as the call continues. If the Auto Scroll button is unpressed, the scroll stops moving.



<!-- block-1333 -->
'Call StatisticsCurrentScenario' 모드의 통신 정보를 보여주며, 'Auto Scroll'과 'Font Size 13'이 선택되어 있습니다. 'FTP-Down App', 'FTP- FTP' 항목에 대한 통신 정보가 표시되며, 'Idle Time', 'Start Time', 'End Time', 'Result', 'Cause', 'Scenario', 'CallType', 'WorkType', 'App Avg Throughput



<!-- sec-0326 -->
## Auto Scroll

<!-- block-1341 -->
.



<!-- sec-0327 block-1334 -->
## Font Size

<!-- block-1335 -->
Change the font size of Call & Detail Message tab.



<!-- block-1336 -->
'Call StatisticsofCurrentScenarios(Bittable1)' 창이 열려 있으며, Font Size가 16으로 설정되어 있습니다. 하단에는 Idle TimeStart, Timind, Timi Result, Causcenari,allTyp,ork,TycApp,Avg ThroughInfo 등이 나열되어 있으며, 마지막에는 11:30:47 3/FTP Server Rep:425 Data channel was



<!-- sec-0329 block-1337 -->
## Call Statistics (All Scenario)

<!-- block-1338 -->
Call Statistics (All Scenarios) window displays overall call statistics.



<!-- block-1344 -->
'CallStatistics/AllScenarios/Mobile1' 모델[M1]의 통계를 나타내며, 'Total'과 'Current' 두 부분에 대해 'Scenario', 'CallType', 'Repeat', 'Total', 'Setup Try', 'Success', 'Setup Fail', 'Incomplete', 'Loss Throughput', 'Error', 'Skip Call', 'Mobile Reset' 등의 카테고리를 포함하고 있습니다. 'Total' 부분에서는



<!-- sec-0331 -->
## Call Statistics (All Scenario)

<!-- block-1345 -->
| Item | Description |
|---|---|
| Scenario | Display the scenario name of the current call in progress. |
| Call Type | Display current call type. |
| Repeat | Display the number of repetitions of AutoCall scenario. |
| Total | Display the number of calls progressed for current call/Total number of calls for current auto call test.<br>(If uses the Setup Try function is applied, the total is PPP setup count.) |
| Setup Try | Display the number of the repeat of AutoCall scenario. |
| Success | Display the number of successful calls for attempted calls. |
| Setup Fail | Display the number of calls declared to Setup Fail. Setup Fail is declared when radio link setup is failed. |
| Incomplete | Display the number of calls which are not successful. This parameter is for data service only. |
| Low Throughput | Display the number of Low Throughput event. Low Throughput event is declared when the measured throughput is lower than the [Ref. Throughput] configured in [FTP NT] or [App – FTP NT]. |
| Error | Display the number and percentage of error calls for attempted calls. |
| Skip Call | Display the number of a skipped call among the total calls. |
| Mobile Reset | Display the number of Mobile Reset. |



<!-- sec-0332 -->
## Call Statistics (All Scenario)

<!-- block-1350 -->
Item Description Click [Generate] button. Export to CSV button Export the currently displayed call statistics data to *.csv format. Setup Fail Display the number of calls declared to Setup Fail. Setup Fail is declared when radio link setup is failed.



<!-- sec-0333 block-1351 -->
## Reservation statistics

<!-- block-1352 -->
Reservation statistics configures reservation autocall measurement for future measurement and displays status of the same.



<!-- sec-0334 block-1353 -->
## Reservation Status

<!-- block-1354 -->
Display autocall measurement reservation information.



<!-- block-1355 -->
'Reservation Statistics' 테이블을 보여주며, 'Reservation Status'와 'Reservation Setting' 두 카테고리가 표시되어 있습니다. 'Timestamp' 열에는 '2022/07/13 17:59:00.259 Reserve Autocall Start: (Line 2 - [Date] 오후 5:59:00)'이라는 메시지



<!-- sec-0336 -->
## Reservation Status

<!-- block-1356 -->
| Item | Description |
|---|---|
| Time stamp | Display reserved time information. |
| Message | Display scheduled Autocall information. |



<!-- sec-0337 block-1357 -->
## Reservation Setting

<!-- block-1358 -->
Reservation setting tab used for setting up autocall measurement date & time, logging option.



<!-- block-1363 -->
'Reservation Statistics' 창을 보여주며, Reservation Status 탭과 Reservation Setting 탭이 표시되어 있습니다. 첫 번째 레코드는 'Date' 타입으로 'Start' 시간이 2024년 8월 1일 18:15:50이며, 'Log'에 표시되어 있습니다. 두 번째 레코드는 'Date'



<!-- sec-0339 -->
## Reservation Setting

<!-- block-1364 -->
| Item | Description |
|---|---|
| Select All | Select all items available |
| Add | Add reservation setting |
| Edit | Edit selected reservation |
| Delete | Delete selected reservation |
| Import | Import reservation setting from *.xls format |
| Export | Export saved reservation setting in *.xls format |
| Apply | Apply reservation setting |



<!-- sec-0340 -->
## Reservation Setting

<!-- block-1369 -->
Port Setting Status

<!-- block-1370 -->
## Port Setting Status window

<!-- block-1371 -->
## monitors the status test UE

<!-- block-1376 -->
connection per mobile port.

<!-- block-1372 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-1373 -->
Item Description Port If the corresponding port is properly synced, this column is shown in green. DM If the corresponding DM port is properly synced, this column is shown in green. Signaling If the Signaling Message is properly received, this column is shown in green. BT If the Bluetooth is properly synced, this column is shown in green. ADB If the ADB command is properly synced, this column is shown in



<!-- sec-0341 -->
## Reservation Setting

<!-- block-1379 -->
Item Description green. (If Smart is synced, this column is shown in green. If Smart is not synced, this column is shown in light green.) TECH Display network technology of test UE.

<!-- block-1380 -->
Unified Events

<!-- block-1385 -->
Unified Events show various Event

<!-- block-1386 -->
Messages such as Handover Event,

<!-- block-1387 -->
Call Event.



<!-- block-1381 -->
13:43:51.442 CallEvent: Failure to get app version (Speed Test) (Ookla) (4.5.1)() 13:43:57.439 Signaling Event: LTE MAC RACH Trigger RACH 13:43:57.749 Signaling Event: LTE MAC RACH Attempt RACH 13:43:54.56



<!-- sec-0343 -->
## Reservation Setting

<!-- block-1382 -->
Item Description Select messages to display in filtered Unified Events. The events are Message Filter classified in different categories like Default, Layer3 etc.



<!-- block-1390 -->
Item Description Input a name for Filter Alias, select a message, and press Add/Edit to create/edit Filter Alias. Filter is applied with OK button. Filtered messages are displayed by selecting the created Filter Alias via Message Filter. Filtering



<!-- sec-0345 -->
## Reservation Setting

<!-- block-1395 -->
Item Description Pause/Resume Pause or Resume the real-time event messages. Export Save the messages as *.txt file format. Clear Delete all Messages displayed. Find Search messages. Time The time the event occurs. Type The type of event message. Name The Event message name. Summary The detail summary for message.

<!-- block-1396 -->
Throughput Info

<!-- block-1401 -->
Throughput info shows various

<!-- block-1402 -->
Throughput information such as

<!-- block-1397 -->
PPP, IP, TCP/UDP.



<!-- block-1398 -->
'Tx Throughput (bps)'와 'Rx Throughput (bps)' 두 부분을 보여주며, 각각의 항목에 'M1'이라는 텍스트가 있습니다. 'Tx Throughput (bps)' 항목에는 'FAX', 'PPP', 'IB', 'TAI', 'APP'가 나열되어 있고, 'Rx Throughput (bps)' 항목에는 'PPP', 'IM', 'TAI',



<!-- sec-0347 -->
## Reservation Setting

<!-- block-1405 -->
Logging Info

<!-- block-1406 -->
## Logging Info shows the current

<!-- block-1407 -->
## Logging file information such as

<!-- block-1408 -->
## File Name, Logging Start/Elapsed

<!-- block-1409 -->
## Time, etc. in real time.

<!-- block-1410 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0348 -->
## Reservation Setting

<!-- block-1415 -->
| Item | Description |
|---|---|
| Directory | The directory to save the current logging file. |
| File name | The name of the current logging file. |
| Logging Start Time | The start logging time of the current test. |
| Logging Elapsed Time | The elapsed logging time of the current test. |
| Autocall Start Time | The start time of the current autocall test. |
| Autocall Elapsed Time | The elapsed time of the current autocall test. |
| Logging Size (drm/drx) | Drm/drx log file size of the current test. (Default) |
| Logging Size (drmp(x)) | Drmp(x) log file size of the current test when Drmp(x) option is checked in Logfile setting. |
| Logging Size (Drmmp(x)) | Drmmp(x) log file size of the current test when Drmmp(x) option is checked in Logfile setting. |
| Disk Free Space | Free space of the default (or configured) path to save log file. |



<!-- sec-0349 block-1416 -->
## Communication Statistics

<!-- block-1417 -->
Communication Statistics displays information related connected test UEs such as Comport, Baudrate etc.

<!-- block-1418 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0350 -->
## Communication Statistics

<!-- block-1423 -->
| Item | Description |
|---|---|
| Comport | Port number |
| Baudrate | Baudrate information |
| Streaming | Streaming On/Off Status |
| Chip DM | Packet statistics transmitted via Chipset DM port |
| Etc. | Packet Statistics transmitted via the port such as ADB other than Chipset DM port. |



<!-- sec-0351 block-1424 -->
## User Defined

<!-- block-1425 -->
User Defined menu monitors parameters of test UE in table, graph, summary info, and cell measurement.

<!-- block-1426 -->
This menu may not be supported depending on XCAL product type.

<!-- block-1427 -->
| Menu | Description |
|---|---|
| Graph | Display parameter information per test UE in graph. |
| Table | Display parameter information per test UE in table. |
| Summary Info | Display parameter data every second per test UE. |
| Cell Measurement | Display signal strength of neighboring Site of test UE. |



<!-- sec-0352 -->
## User Defined

<!-- block-1432 -->
Graph

<!-- block-1433 -->
## Graph window displays parameter

<!-- block-1434 -->
## information per test UE in graph.



<!-- block-1435 -->
'Samsung LTE (94adv)'의 'LPHY Channel Quality Info'에 대한 그래프를 보여주며, 'PcCell(CINR[2,2,PHY])'가 선택되어 있습니다. 그래프에는 'Value'가 4.00로 표시되며 오렌지색으로 나타나 있습니다. 하단에는 'PCCell CINRH[1.LPHY]'와 'PCCell



<!-- sec-0354 -->
## User Defined

<!-- block-1436 -->
Select Right click on Graph, and graph mouse menu appears.

<!-- block-1437 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-1438 -->
| Item | Description |
|---|---|
| Remove | Delete the chosen parameter. |
| X Range | Set the range of X-axis of the Graph which displays the value of the chosen parameter. (unit: second) |



<!-- sec-0355 -->
## User Defined

<!-- block-1443 -->
| Item | Description |
|---|---|
| Y Range (Min) | Set Y axis of each graph. |
| Line Graph | Select Line Graph, Filled Line Graph, or Bar Graph.<br>Display data in line graph. |
| Filled Line Graph | Select Line Graph, Filled Line Graph, or Bar Graph.<br>Display data in filled line graph. |
| Bar Graph | Select Line Graph, Filled Line Graph, or Bar Graph.<br>Display data in bar graph. |
| Create Favorite | Save the setting of the chosen parameters as favorite alias. |
| Delete Favorite | Delete the Favorite alias previously generated. |
| Show Parameter List | Check: Display the parameter set-up window.<br>Uncheck: Does not show up the parameter set-up window. |



<!-- sec-0356 -->
## User Defined

<!-- block-1448 -->
Table

<!-- block-1449 -->
## Table window displays parameter

<!-- block-1450 -->
## information per test UE in table.



<!-- block-1451 -->
'LTE Ojady'와 'Common'의 알림 및 사용자 알림 정보를 나타내며, 시간과 PCle의 다양한 측정값을 포함하고 있습니다. 'Time' 열은 16:27:12에서 16:27:48까지의 데이터를 보여주며, 각 측정값은 PCle의 다양한 측정 항목에 따라



<!-- sec-0358 -->
## User Defined

<!-- block-1452 -->
Right click on Table, and table mouse menu appears.



<!-- block-1453 -->
'Remove', 'Max Display Time', 'Time Format', 'Create Favorite', 'Delete Favorite', 'Show Parameter List', 'Size All Columns to Fit' 등의 옵션을 보여주며, 'Show Parameter List'가 선택되어 있습니다.



<!-- sec-0360 -->
## User Defined

<!-- block-1454 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-1455 -->
| Item | Description |
|---|---|
| Remove | Delete the chosen parameter. |
| Max Display Time | Set the maximum line to display in the window. (Max.999) |



<!-- sec-0361 -->
## User Defined

<!-- block-1460 -->
| Item | Description |
|---|---|
| Time Format | Set the time format |
| Create Favorite | Save the setting of the chosen parameter’s favorite alias.<br>Parameter selection setting is added under Favorite tree. |
| Delete Favorite | Delete the Favorite previously generated. |
| Show Parameter List | Check: Display the parameter set-up window.<br>Uncheck: Does not show up parameter set-up window. |
| Size All Columns to Fit | Fit column in accordance with data size. |

<!-- block-1461 -->
Summary Info

<!-- block-1465 -->
Summary Info window displays

<!-- block-1466 -->
parameter data every second per

<!-- block-1462 -->
## test UE. The parameters from all



<!-- sec-0362 -->
## User Defined

<!-- block-1469 -->
## devices interfaced can be

<!-- block-1470 -->
## monitored on this window.

<!-- block-1471 -->
## The serial number(M1,M2,M3) in

<!-- block-1472 -->
## which the mobile devices are

<!-- block-1473 -->
## connected are displayed in front of

<!-- block-1474 -->
## the Mobile number to avoid

<!-- block-1475 -->
confusion.



<!-- block-1480 -->
AirPlane Mode(SPP) Smart App Status 창에서 'User Defined Summary Info' 창을 보여줍니다. Qualcomm와 Samsung의 기기 정보가 나열되어 있으며, M1^2와 M2^2가 빨간색으로 표시되어 있습니다. M1^2는 '9193121576869'이고, M2^2는 '17021



<!-- sec-0364 -->
## User Defined

<!-- block-1481 -->
Right click on the table and Summary Info mouse menu appears.

<!-- block-1482 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-1483 -->
| Item | Description |
|---|---|
| Remove/Reorder Parameter | Remove or move up or down the selected or currently displayed parameter data. |
| Show Parameter List | Show/Hide parameter list section. |
| Create Favorite | Save parameter selection setting in Favorite.<br>Parameter selection setting is added under Favorite tree. |
| Delete Favorite | Delete Favorite tree. |
| Grid Setting | Adjust height and weight of table and change font size. |



<!-- sec-0365 -->
## User Defined

<!-- block-1488 -->
Cell Measurement

<!-- block-1489 -->
## Cell Measurement window

<!-- block-1490 -->
## displays PCI information of

<!-- block-1495 -->
corresponding technology.

<!-- block-1491 -->
The signal strength of

<!-- block-1492 -->
neighboring site and

<!-- block-1496 -->
corresponding information may

<!-- block-1497 -->
differ in accordance with

<!-- block-1498 -->
technology. You can set color



<!-- sec-0366 -->
## User Defined

<!-- block-1501 -->
## setting, font size, number of

<!-- block-1502 -->
## neighbor cell cities, etc. in User

<!-- block-1509 -->
defined Cell Meas Setting.



<!-- sec-0367 -->
## Call Statistics

<!-- block-1503 -->
'Card Metadata' 창에서 'L1.TT1 misctransf(m)'과 'L1.TT1 FS(S/64m)'의 그래프를 보여줍니다. 빨간색과 초록색의 바가 있으며, 'Dingplay', 'Ding', 'Temp-Ding'이라는 세 개의 데이터를 나타내며, 각각의 PCI, Index, Sector ID, RASD

<!-- block-1504 -->
Call Statistics



<!-- sec-0368 -->
## User Defined

<!-- block-1505 -->
Call Statistics menu monitors call statistics information of test UE.

<!-- block-1506 -->
| Menu | Description |
|---|---|
| IP(IMS/Internet) Table | Display IP(IMS/Internet) information allocated to the test UE. |



<!-- sec-0369 -->
## User Defined

<!-- block-1512 -->
| Call Statistics | Display call statistics information per test UE. |
|---|---|
| Call statistics Per Cell ID | Display throughput and call information for each cell. |
| Application Statistics | Display running autocall stats. |
| Port Status | Display connection status of port. |
| LTE/5G Cell Throughput | Display throughput of each cell in real time. |
| KPI Summary Table | Display LTE KPI information per test UE. |
| Analysis Graph | Display LTE KPI information per test UE in graph. |
| Android System Table | Display HW, RF KPI, and other information per test UE. |
| Android System Graph | Display HW, RF KPI, and other information per test UE in graph. |

<!-- block-1513 -->
IP(IMS/Internet) Table

<!-- block-1518 -->
IP(IMS/Internet) Table window

<!-- block-1519 -->
displays IP(IMS/Internet)

<!-- block-1514 -->
## information allocated to the test

<!-- block-1515 -->
UE.



<!-- block-1522 -->
2MGS SL_00001/00006/00CZC7/08775



<!-- sec-0371 block-1523 -->
## Setting

<!-- block-1524 -->
Setting button in the top right corner opens Detach/Attach Control window to repeat Attach and Detach the test UE embedded Qualcomm chipset only.



<!-- block-1525 -->
'Detach/Attach Control' 창을 보여주며, 1부터 8까지의 모바일 기기(Mobile 1 ~ Mobile 6)가 표시되어 있습니다. 1~6은 'Select All' 버튼, 'NV Read/Write Ver2(Qualcomm)' 버튼, 'Detach' 및 'Attach' 버튼, 'OK' 및 'Cancel' 버튼으로 구성된 버튼이 있습니다



<!-- sec-0373 -->
## Setting

<!-- block-1526 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0374 block-1527 -->
## Call Statistics

<!-- block-1528 -->
The Call Statistics window displays call statistics information per test UE.

<!-- block-1529 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-1530 -->
| Item | Description |
|---|---|
| Slot tab | Display call statistics information per slot. Each slot tab includes 4 mobiles each. |



<!-- sec-0375 -->
## Call Statistics

<!-- block-1535 -->
| Item | Description |
|---|---|
| All Info tab | Display summarized call statistics information per test UE and start or stop logging by mobile port. |
| Summary tab | Display summarized AutoCall test information of all test UE. |
| Scenario button | Open [AutoCall Scenario Setting] window. |
| Event Color | Click the combo box, select color to mark call events less than the configured [Count] in the middle. |
| Count | Input number of the event. |
| Success Rate | Click the combo box, select color to mark success rate less than the configured [%] in the middle. |
| Apply | Apply the color and data setting. |
| Export to CSV | Export the currently displayed call statistics in csv format. |



<!-- sec-0376 block-1536 -->
## Port Status

<!-- block-1537 -->
Port Status window displays connection status of port.

<!-- block-1538 -->
| Item | Description |
|---|---|
| Error Port | Re-open the error ports only. |
| All Port | Re-open all ports. |
| Reopen | Transmit the configured Reopen command to the test UE. |



<!-- sec-0377 -->
## Port Status

<!-- block-1543 -->
LTE/5G Cell Throughput

<!-- block-1544 -->
## LTE/5G Cell Throughput window

<!-- block-1545 -->
## displays throughput of each cell

<!-- block-1546 -->
in real time.



<!-- block-1547 -->
RX Freq.가 3428.85MHz(5GNR)이고, Cell ID가 476인 DL과 UL 모두 0.00Mbps의 데이터를 나타낸다.



<!-- sec-0379 -->
## Port Status

<!-- block-1548 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-1549 -->
KPI Summary Table

<!-- block-1550 -->
## KPI Summary Table window

<!-- block-1551 -->
## displays 5G/LTE KPI information

<!-- block-1552 -->
per test UE.



<!-- block-1553 -->
'PUSCH' 탭에서 'SearchCandidate...' 항목에 'PCP2-MACHCell1...'과 'PARAMETERSPCP2-MACHCell1...'이라는 이름의 항목이 표시되어 있으며, Alias는 'ADDEDER'로 표시되어 있습니다. 'PCell SCell1'이라는 열에 1부터 8까지의 숫자가 나열되어 있으며, 1, 2, 3



<!-- sec-0381 -->
## Port Status

<!-- block-1558 -->
Item Description Parameter Tree Double-click to select a parameter in the parameter tree to monitor. Alias Input a new alias name in the entry field, select combination of parameters to monitor, and click [Add/Edit] button. The selected parameters are saved as the entered Alias name like Favorite feature and can be re-opened easily. Show Tree Show or hide parameter tree. (Min.) Configure color and data range for minimum value. Data lower than the configured value is marked in the configured color. (Max.) Configure color and data range for maximum value. Data higher than the configured value is marked in the configured color. Apply Apply MIN and MAX setting.

<!-- block-1559 -->
Analysis Graph

<!-- block-1565 -->
Analysis Graph window displays

<!-- block-1566 -->
LTE KPI information per test UE

<!-- block-1560 -->
in graph.



<!-- block-1561 -->
'PDSCH Code Rate' 설정 창을 보여주며, 'Select All' 버튼이 활성화되어 있고, 'Alias P_a_init' 항목이 선택되어 있습니다. 'Add/Edit/Del' 버튼 중 'Del' 버튼이 선택되어 있습니다. 화면 중간에는 'Serve PC2BC(Cell) : 13:54:08'와 '8011



<!-- sec-0383 -->
## Port Status

<!-- block-1562 -->
Cell & UE Setting



<!-- sec-0384 -->
## Port Status

<!-- block-1569 -->
Select mobile port# and cell to display in graph. [0-512] is the range of Cell ID, and only the corresponding Cell ID is displayed in the graph. [Cell Count] is the number of cells to display in graph and is used when comparing parameters per Cell.

<!-- block-1570 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0385 block-1571 -->
## Android System Table

<!-- block-1572 -->
The Android System Table window displays HW, RF KPI, and other information per test UE.

<!-- block-1573 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-1574 -->
| Item | Description |
|---|---|
| Parameter Tree | Double-click to select a system information item in the parameter tree to monitor. |
| Alias | Input a new alias name in the entry field, select combination of system information items to monitor, and click [Add/Edit] button. The selected items are saved as the entered Alias name like Favorite feature and can be re-opened easily. |
| Show Tree | Show or hide system information tree. |
| Clear | Delete all currently displayed system information data in the window. |
| (Min.) | Configure color and data range for minimum value. Data lower than the configured value is marked in the configured color. |
| (Max.) | Configure color and data range for maximum value. Data higher than the configured value is marked in the configured color. |
| Apply | Apply MIN and MAX setting. |



<!-- sec-0386 -->
## Android System Table

<!-- block-1592 -->
Apply Apply MIN and MAX setting.

<!-- block-1579 -->
Android System Graph

<!-- block-1580 -->
## Android System Graph window

<!-- block-1581 -->
## displays HW, RF KPI, and other

<!-- block-1582 -->
## information per test UE in graph.



<!-- block-1583 -->
'LTE' 데이터 상태를 나타내며, 'A_test' 알리스가 선택되어 있습니다. 그래프에는 CH Level이 26218과 26288 사이에서 오름차순으로 변화하고 있으며, 'AdJUST' 버튼이 활성화되어 있습니다. 그래프의 오른쪽에는 CH Level이 -5로 표시되어 있습니다.



<!-- sec-0388 block-1584 -->
## Cell & UE Setting

<!-- block-1585 -->
Select mobile port# and cell to display in graph. [0-512] is the range of Cell ID, and only the corresponding Cell ID is displayed in the graph. [Cell Count] is the number of cells to display in graph and is used when comparing parameters per Cell.



<!-- block-1586 -->
'0-512' 범위의 데이터를 1부터 6까지의 열에 분배하고, 각 열에는 'M001'부터 'M006'까지의 코드가 나열되어 있다.



<!-- sec-0390 -->
## Cell & UE Setting

<!-- block-1587 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0391 block-1588 -->
## Mobile Reset

<!-- block-1589 -->
Mobile Reset window transmits the commands to reset the connected mobile devices.



<!-- block-1595 -->
'Mobile Reset' 창으로, 1부터 4까지 1~4의 모바일과 5~6의 모바일을 나타내며, 'Select All', 'OK', 'Cancel' 버튼이 있는 창입니다.



<!-- sec-0393 -->
## Mobile Reset

<!-- block-1596 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0394 block-1597 -->
## Window

<!-- block-1598 -->
The window menu selects how to arrange windows in the workspace and closes the worksheet.

<!-- block-1599 -->
| Item | Description |
|---|---|
| Cascade (F10) | Arrange parameter windows in tiered workspace. |
| Title Horizontally (F11) | Arrange parameter windows in workspace horizontally. |
| Title Vertically (F12) | Arrange parameter windows in workspace vertically. |
| Close | Close the current window. |
| All Close (Current Worksheet) | Close the current worksheet. |
| All Close (All Worksheet) | Close all worksheets opened. |



<!-- sec-0395 block-1600 -->
## Help

<!-- block-1601 -->
Help menu monitors XCAL product version information, accesses to the remote support, and User Guide.

<!-- block-1605 -->
Item Description

<!-- block-1602 -->
### About



<!-- sec-0396 -->
## About

<!-- block-1608 -->
Show XCAL product version information.

<!-- block-1609 -->
[Key Info] button: Display XCAL HW version, supportable technologies, chipset, application, map engine information, etc.



<!-- sec-0397 block-1610 -->
## Remote Access

<!-- block-1611 -->
Accesses to the remote support. This function is accessible only when the network is connected.



<!-- sec-0398 block-1612 -->
## Help

<!-- block-1613 -->
Open User Guide, Quick Guide, Features Guide per technology.



<!-- sec-0399 block-1614 -->
## Language

<!-- block-1615 -->
Select Language between English and Chinese.



<!-- sec-0400 block-1616 -->
## Icon Bar

<!-- block-1617 -->
Most frequently used functions can be approached by simply clicking the user-friendly and intuitive icons in the Icon bar.

<!-- block-1621 -->
Icon

<!-- block-1622 -->
Description

<!-- block-1618 -->
[Port Setting]



<!-- sec-0401 -->
## Icon Bar

<!-- block-1625 -->
Configure serial port setting between test mobiles and SW. (Port Setting)

<!-- block-1626 -->
[Manual Logging]

<!-- block-1627 -->
Save measurement data.



<!-- block-1628 -->
파일 icon과 함께 보이는 파일이 있는 상태입니다.



<!-- sec-0403 -->
## Icon Bar

<!-- block-1629 -->
[Log Path]

<!-- block-1630 -->
Open the directory where the log file is saved in.

<!-- block-1631 -->
[Swap Log]

<!-- block-1632 -->
Activated and operated for Manual Logging only.

<!-- block-1633 -->
Click this button in the middle of manual logging to split the logging file.



<!-- sec-0404 -->
## Icon Bar

<!-- block-1638 -->
[Replay]

<!-- block-1639 -->
Replay logging data.

<!-- block-1640 -->
[Autocall]

<!-- block-1641 -->
Start AutoCall.



<!-- block-1642 -->
'!' 글자를 보여줍니다.



<!-- sec-0406 -->
## Icon Bar

<!-- block-1643 -->
[Call Stop]

<!-- block-1644 -->
Stop AutoCall.



<!-- block-1645 -->
'暂停' 버튼을 나타내며, 그 버튼은 플레이어에서 멈추는 기능을 나타내는 것입니다.



<!-- sec-0408 -->
## Icon Bar

<!-- block-1646 -->
[Pause]

<!-- block-1647 -->
Pause AutoCall test after the current call in the progress is ended.

<!-- block-1648 -->
ex) When [Total Count] is set as 10 and user clicks this button in the middle of the third call in progress, XCAL pauses as soon as the third call is ended.



<!-- block-1649 -->
'이미지에 보이는 글자'로 이루어져 있습니다.



<!-- sec-0410 -->
## Icon Bar

<!-- block-1650 -->
[Autocall Control]

<!-- block-1651 -->
Start/Stop AutoCall per Mobile Ports and Sync/Cycle group setting in Autocall Scenario setting window.

<!-- block-1652 -->
[Alarm]

<!-- block-1653 -->
Notify alarms in accordance with the alarm setting.



<!-- sec-0411 -->
## Icon Bar

<!-- block-1658 -->
[Map]

<!-- block-1659 -->
Display major RF parameters and Call result on Real Time Mapping.



<!-- sec-0412 block-1660 -->
## [Inbuilding]

<!-- block-1661 -->
Start inbuilding test. Inbuilding test conducts a call test inside of a building or subway by configuring test points (fixed, moving, subway).



<!-- block-1662 -->
검은색 배경 위에 노란색의 검은색 원 안에 빛나는 노란색 구름이 있는 검은색 링크 아이콘과 같은 모양이 보입니다. 링크 아이콘은 검은색 링크 링크 아이콘과 같은 모양이 보입니다. 링크 아이콘은 검은색 링크 링크 아이콘과 같은 모양이



<!-- block-1663 -->
검색기구의 로고로, 검은색 배경에 노란색의 시계와 마우스 커서가 보입니다.



<!-- sec-0415 -->
## [Inbuilding]

<!-- block-1664 -->
[Trace]

<!-- block-1665 -->
Option for User Defined feature.

<!-- block-1666 -->
Trace data in past time. The orange icons on Trace bar moves 10 seconds back and forth

<!-- block-1667 -->
between data, and the pink icons moves 1 second back and forth.



<!-- block-1668 -->
'TransparentRate'라는 항목을 나타내며, 오른쪽에 'TranslucentRate'라는 글자가 보입니다. 이 이미지는 오렌지, 보라색, 분홍색의 원으로 구성되어 있으며, 각 원은 서로 다른 방향을 가리키는 방향표시기와 같습니다.



<!-- sec-0417 -->
## [Inbuilding]

<!-- block-1669 -->
Transparent Rate window is shown or hidden when Trace Icon is pressed.



<!-- block-1670 -->
'書'이라는 글자와 오렌지색의 책표지를 보여줍니다.

<!-- block-1671 -->
### [Sync]



<!-- sec-0419 -->
## [Sync]

<!-- block-1676 -->
Synchronize data in LTE Handover, Load Balancing Info, DM Message, User defined, and Signaling Message windows. If double-clicking the certain message, messages with the identical time information is highlighted and displayed.



<!-- sec-0420 block-1677 -->
## [Clear Msg]

<!-- block-1678 -->
Delete all messages in the opened windows in the current worksheet at once. Message in the other opened windows in the other worksheets are not removed.

<!-- block-1679 -->
[Remote]

<!-- block-1680 -->
Ready to access to Remote.



<!-- block-1681 -->
"이 이미지는 녹색 배경에 'android'이라는 글자와 그 아래에 작은 녹색 별 모양의 아이콘으로 구성되어 있습니다."



<!-- sec-0422 block-1682 -->
## [Smart Status]

<!-- block-1683 -->
Control and check the status of applications synced to each test UE.

<!-- block-1684 -->
[RTU Setting]

<!-- block-1685 -->
Connect to Server(X-Manager) to monitor or control XCAL remotely. Function License is required.



<!-- sec-0423 block-1686 -->
## [Window]

<!-- block-1687 -->
Select how to arrange windows in the workspace and close worksheet.



<!-- block-1688 -->
'이 이미지는 두개의 검은색 버튼과 하나의 아래로 가는 줄이 보입니다.'



<!-- sec-0425 block-1689 -->
## [Alignment]

<!-- block-1690 -->
To cascade windows, to show windows stacked(vertically)/side by side(horizontally) or close all windows.

<!-- block-1691 -->
[Color Scheme]

<!-- block-1692 -->
Change the theme color of XCAL.



<!-- sec-0426 block-1697 -->
## Tree menu

<!-- block-1698 -->
XCAL offers a Tree menu so that users can search the information.

<!-- block-1699 -->
This sub-chapter describes the general tree menu items frequently used, based on Qualcomm chipset.



<!-- sec-0427 block-1700 -->
## Tree Composition

<!-- block-1701 -->
The tree menu divided into two parts, Device List to control the connected UEs and Supported KPIs to search the list of KPIs easily.



<!-- block-1702 -->
'iCALS v0.0.22.00'라는 프로그램의 설정 화면을 보여주며, 'Devices List'와 'Supported KMPs' 부분에 주목할 만하다. 'Devices List'에는 'Module 1 (38A-684480)'와 'Scanner' 1과 2, 'GPS (iCalS v0.0.22



<!-- sec-0429 -->
## Tree Composition

<!-- block-1703 -->
| Item | Descriptions |
|---|---|
| Device List | Shows the information and status of the connected Mobile devices, Scanner, and GPS.<br>User can activate/deactivate, start/stop Manual Logging or Autocall via right click. |
| Supported KPIs | Shows KPI list according to the Chipset type of selected device.<br>User can search KPIs directly or expand the list via the plus button. |



<!-- sec-0430 block-1708 -->
## Device List

<!-- block-1709 -->
Device List shows the information and status of the connected Mobile devices, Scanner, and GPS. XCAL automatically detects and displays the device connected to PC via USB. The interfaced device icon is changed from grey to green.



<!-- block-1710 -->
XCAL5 O5.0.22.0.N 프로그램의 'Devices List' 화면을 보여주며, 'Mobile'과 'Scanner' 두 카테고리에 대한 장치 목록을 나타내고 있습니다. 'Mobile' 카테고리에는 Mobile 1부터 Mobile 6까지의 장치가, 'Scanner' 카테고리에는 Scanner 1과 Scanner 2



<!-- block-1711 -->
XCAL5 O5.0.22.0.N 파일의 'Mobile'과 'Scanner' 목록을 보여주며, 'Mobile 1(SM-A5456E)'가 CP Chip Model: SHANNON5318AP과 MIN: 918591236079를 나타내며, 'Mobile 2'부터 'Mobile 6'까지가 나열되어



<!-- sec-0433 -->
## Device List

<!-- block-1712 -->
| Item | Description |
|---|---|
| Deactivate | Deactivate the interfaced device. |
| Logging Start/Stop | Start/Stop Manual Logging with the selected device. |
| Autocall Start/Stop | Start/Stop Autocall with the selected menu. |
| Airplane Mode ON | Turn ON the Airplane Mode. |
| Airplane Mode OFF | Turn OFF the Airplane Mode. |
| Device Controller | Opens the ADB Device Controller window. |



<!-- sec-0434 block-1713 -->
## Activate/Deactivate

<!-- block-1714 -->
Activate the detected device with a right-mouse click.



<!-- sec-0435 -->
## Right click again If you want to deactivate the interfaced device. Also, you may start Manual Logging & Autocall, turn Airplane mode On/Off with the same mouse menu.

<!-- block-1719 -->
'File', 'Setting', 'Statistics/Status', 'User Defined', 'Call Statistics' 메뉴가 있는 그래픽 인터페이스의 'Devices List' 창을 보여줍니다. 'Mobile' 항목 아래에 'Mobile 1 (SM-A546E)'가 활성화되어 있고, 'Activate' 버튼이 활성화됩니다. 오른쪽 창에는 'Mobile 1'에 대한

<!-- block-1720 -->
Right click again If you want to deactivate the interfaced device. Also, you may start Manual Logging & Autocall, turn Airplane mode On/Off with the same mouse menu.



<!-- sec-0436 block-1721 -->
## GPS

<!-- block-1722 -->
When clicking GPS interfaced, the detailed GPS information would appear in Supported KPIs below.



<!-- block-1723 -->
'GPS' 폴더 내에 'GPS Status', 'GPS Satellite Status', 'GPS Serial Monitor'라는 파일이 있는 것을 보여줍니다.



<!-- sec-0438 block-1724 -->
## Supported KPIs

<!-- block-1725 -->
The various KPIs lists are supported.

<!-- block-1726 -->
| Item | Description |
|---|---|
| Message | Common Messages irrespective of Chipset Type |
| Layer3 KPI | Messages by Tech such as 5GNR, LTE, or etc. |
| RF KPI | ENDC (5GNR+LTE) Summary Info |
| Chipset KPI | Messages by the chipset type |
| XCAL-Smart | Messages related to XCAL-Smart App and Android |
| Autocall KPI | Messages related to AutoCall |



<!-- sec-0439 -->
## Supported KPIs

<!-- block-1731 -->
Search Keyword

<!-- block-1732 -->
## Users can directly search the KPI

<!-- block-1733 -->
## to find in Search Keyword.

<!-- block-1734 -->
Message

<!-- block-1735 -->
## Message lists common Messages of

<!-- block-1736 -->
## collected logs no matter of Chipset

<!-- block-1737 -->
Type.

<!-- block-1741 -->
Menu Description

<!-- block-1738 -->
Signaling Message Display layer3 message measured in the test UE in use.



<!-- sec-0440 -->
## Supported KPIs

<!-- block-1744 -->
| Menu | Description |
|---|---|
| Signaling Message | Display layer3 message measured in the test UE in use. |
| Alarm Event Manager | Display Alarm history occurred by the configured Alarm setting. |
| Packet (Modem) Message | Display the packet messages measured in the test UE during data service such as LCP, CHAP, IPCP, IP, TCP, UDP, ICMP. |
| Packet Capture Viewer | Display the captured packet messages coming from the test UE. |
| FTP Control Message | Display major call event and messages for FTP call test. |
| LBS Message | Display LBS Message. |
| LCS Message | Display LCS Message |
| PPP Frame (Mobile Packet) Message | Display PPP frame and related information including UM/RM/AN Frame. |
| AirPCap Message | Display AirPCap Message |
| HTTP/SIP Message | Display messages related to HTTP and SIP. |



<!-- sec-0441 block-1745 -->
## Signaling Message

<!-- block-1746 -->
The Signaling Message window displays layer3 messages measured in the test UE currently in use.



<!-- block-1747 -->
'SignalingMessage (Module: 1)' 창을 보여주며, 메시지 파일 필터링, 필터링, 패스, 엔트로, 수직, 클리어, 찾기, 색상 설정, 상세, 상세 메시지 창, Hex 창을 포함하고 있습니다. 메시지에는 LTEpaging 메시지가 반복적으로 나타나며, PCCCH



<!-- sec-0443 -->
## Signaling Message

<!-- block-1750 -->
Item

<!-- block-1751 -->
Description



<!-- sec-0444 block-1754 -->
## Message Filter

<!-- block-1755 -->
Click [Filtering] button to select filter name.

<!-- block-1756 -->
[Filtered Message] window shows the filtered message flow.

<!-- block-1757 -->
Filtering

<!-- block-1758 -->
Add/Delete/Edit message filter.



<!-- sec-0445 -->
## Filtering2

<!-- block-1759 -->
'Message FilteringDialog' 창을 보여주며, LTE 필터링에 'LTE', 'WCCOMA', 'GSM(RR)', 'LTE', 'NbIoT', 'NAS', '5G', '5GNR', '5GNR NAS', 'SIP' 등 다양한 네트워크 기술을 포함하고 있습니다. 'LTE' 필터의 체크박스가 선택되어 있으며,

<!-- block-1760 -->
Filtering2



<!-- sec-0446 -->
## Message Filter

<!-- block-1761 -->
Display the messages filtered in [Message Filtering Dialog] window in [Signaling Filter Message]

<!-- block-1762 -->
window.



<!-- sec-0447 -->
## Pause/Resume

<!-- block-1767 -->
'Signaling Filter Message (Mobile1)' 창을 보여주며, LTE 통신에 대한 메시지 정보를 나타내고 있습니다. 메시지에는 LTE paging과 DL/PLCH paging 등이 반복적으로 나타나며, PC-Timestamp과 PCH_Message 정보가 포함되어 있습니다. PC-Timestamp은 '2024.03.28 야간 23:11.11

<!-- block-1768 -->
Pause/Resume



<!-- sec-0448 -->
## Message Filter

<!-- block-1769 -->
Pause/Resume message flow.

<!-- block-1770 -->
If message flow is stopped by [Pause] button, messages are saved while logging is in progress.

<!-- block-1771 -->
Export

<!-- block-1772 -->
Export the current message to the viewer in *.txt format.

<!-- block-1773 -->
Hex

<!-- block-1774 -->
Display hex code.

<!-- block-1775 -->
Vertical

<!-- block-1776 -->
Adjust the location of [Detail] and [Hex] fields vertically, horizontally, or with None option (Parsing window appears when double-clicking the messages).

<!-- block-1777 -->
Clear

<!-- block-1778 -->
Delete all messages shown in the window.

<!-- block-1779 -->
Find

<!-- block-1780 -->
Find message.

<!-- block-1781 -->
String Color Setting

<!-- block-1782 -->
Click this button to show a particular message in configured color in the [Detail] message field.

<!-- block-1783 -->
Detail

<!-- block-1784 -->
Display detailed message.



<!-- sec-0449 -->
## Message Filter

<!-- block-1789 -->
Show Chipset Time

<!-- block-1790 -->
Display chipset time.

<!-- block-1791 -->
Show SIP

<!-- block-1792 -->
Display SIP Message.

<!-- block-1793 -->
Message window

<!-- block-1794 -->
## Display signaling message.

<!-- block-1795 -->
At the top left.

<!-- block-1796 -->
Filtered Message window

<!-- block-1797 -->
At the bottom left.

<!-- block-1798 -->
Display the selected parameter information.

<!-- block-1799 -->
Detailed Message Information window

<!-- block-1800 -->
At the right or top. The location varies in accordance with [Vertical] button setting.

<!-- block-1801 -->
Display parameter information of the selected message.

<!-- block-1802 -->
Hex window

<!-- block-1803 -->
At the left or bottom. The location varies in accordance with [Vertical] button setting.

<!-- block-1804 -->
Display Hex code of the message selected in Message field.

<!-- block-1805 -->
Time

<!-- block-1806 -->
Show Time Stamp for CAI message flow.

<!-- block-1807 -->
Channel

<!-- block-1808 -->
Show message transfer channel.



<!-- sec-0450 -->
## Message Filter

<!-- block-1813 -->
ID

<!-- block-1814 -->
Show message ID.

<!-- block-1823 -->
Message

<!-- block-1815 -->
Show message name.

<!-- block-1824 -->
Alarm Event Message



<!-- block-1816 -->
Alarm Event Manager(Mobile1)에서 '01077952533 (M1)'가 선택되어 있으며, 'Export'와 'As Text' 버튼이 활성화되어 있습니다. 'Time(mssec)' 칸에 '14:43:44.839'이 입력되어 있고, 'Message' 칸에는 'Autocall End(1)'이 쓰여 있습니다. ON이



<!-- sec-0452 -->
## Message Filter

<!-- block-1817 -->
| Item | Description |
|---|---|
| Export [As Excel] | Save Alarm history list as excel format. |
| Export [As Text] | Save Alarm history list as txt format. |
| Clear | Delete Alarm history displayed from the selected/All devices. |
| Alarm Setting | Set the Alarm condition. |



<!-- sec-0453 block-1818 -->
## Packet (Modem) Message

<!-- block-1819 -->
Packet (Modem) Message window displays the packet messages measured in the test UE during data service such as LCP, CHAP, IPCP, IP, TCP, UDP, ICMP. The packet messages are shown in time order.



<!-- block-1820 -->
'Packet(Modem) Message (Mobile1)'라는 제목의 화면을 보여주며, 'Mobile1 (M1)'라는 탭이 활성화되어 있습니다. 화면에는 'Time', 'Dir', 'Type', 'Code'라는 열이 있으며, 왼쪽과 오른쪽은 모두 검은색입니다. 'Pause'가 표시된 탭은 'Mobile1 (M1)'으로



<!-- sec-0455 -->
## Packet (Modem) Message

<!-- block-1827 -->
| Item | Description |
|---|---|
| Pause/Resume | Pause or resume the incoming message flow. |
| Time | Display timestamp of message. |
| Dir | Display the direction of message flow.<br>Rx: Receiving (Network>PC/MS)<br>Tx: Transmitting (PC/MS>Network) |
| Type | Display packet message type. |
| Code | Display message name along with Seq/Ack number. |
| Message Window | Display LCP, CHAP, IPCP, IP, TCP, UDP encountering during data service at the left. |
| Protocol Analysis Window | Display detailed information of packet message at the right.<br>Not supported depending on XCAL product type. |



<!-- sec-0456 block-1828 -->
## Packet Capture Viewer

<!-- block-1829 -->
Packet Capture Viewer window displays the captured packet messages coming from the test UE.



<!-- block-1834 -->
'Packet Capture Viewer (Mobile1)'의 화면을 보여주며, 'Detail Message Window', 'Filter Message Window', 'Hex Message Window' 세 부분으로 나뉘어 있습니다. 'Detail Message Window'에는 수많은 패킷 정보가 표시되어 있으며, 'Filter Message Window'와 'Hex Message Window'에는 특정 패킷의 상세 정보와 해시 메시지가 보입니다. 'Change Cache



<!-- sec-0458 -->
## Packet Capture Viewer

<!-- block-1835 -->
Item Description Detail Display detailed messages. Hex Display hex code. Pause Pause packet capture. Clear Clear currently displayed messages. Filter Display filtered messages only. Export Export the displayed messages. Manual Capture Display general packet messages. Vertical Display Detail and Hex screen vertically or horizontally. Column Setting Select columns to display. Display Broadcast Check: Display broadcast message. Uncheck: Display no broadcast message. All packet messages are collected regardless of the broadcast option.



<!-- sec-0459 -->
## Packet Capture Viewer

<!-- block-1840 -->
Item Description Message Window Display message at the top left. Filtered Message Display the filtered message. Window Detail Message Display the detailed parameters of message selected in Message Window window. Hex Window Display Hex code of message selected in Message window.

<!-- block-1841 -->
FTP Control Message

<!-- block-1842 -->
## FTP Control Message window

<!-- block-1843 -->
## displays major call events and

<!-- block-1847 -->
messages for FTP Call test.

<!-- block-1844 -->
| Item | Description |
|---|---|
| As Excel | Export the statistical data in *.xls format. |
| As Txt | Export the statistical data in *.txt format. |
| Clear | Delete all messages currently shown in the window. |
| Time | Display timestamp of message. |
| Session ID | Display the session ID currently logged in. |
| Dir | Display the directory currently connected. |
| Message | Display the message currently in progress. |



<!-- sec-0460 -->
## Packet Capture Viewer

<!-- block-1860 -->
Message

<!-- block-1850 -->
Display the message currently in progress.

<!-- block-1851 -->
PPP Frame (Mobile Packet) Message

<!-- block-1852 -->
## PPP Frame (Mobile Packet)

<!-- block-1853 -->
## Message window displays PPP

<!-- block-1854 -->
## frame and related information

<!-- block-1855 -->
## including UM/RM/AN frame.



<!-- block-1856 -->
PPP Framed Mobile Packet Message 모드의 패킷 메시지 표시 화면을 보여주며, 'Detail Message Window', 'Filter Message Window', 'Hex Message Window' 세 부분을 포함하고 있습니다. 'Detail Message Window'에는 시간(ms), 칩셋 시간, 타입, 원본, 목적지, 프로토콜, 포트, 세트 번호 등 정보가 표시되어 있으며, '



<!-- sec-0462 -->
## Packet Capture Viewer

<!-- block-1857 -->
Item

<!-- block-1861 -->
Description



<!-- sec-0463 -->
## Packet Capture Viewer

<!-- block-1864 -->
Detail Display detailed messages. Hex Display hex code. Pause Pause to display PPP messages. Clear Delete currently displayed messages. Filter Display filtered messages only. Export Export the displayed messages in *.txt file format. Vertical Display Detail and Hex screen vertically or horizontally. Column Setting Select columns to display. Reset Reset Tx and Rx packet count to 0. Message Window Display message at the top left. Filtered Message Display the filtered messages. Window Detail Message Display the detailed parameters of message selected in Message Window window. Hex Window Display hex code of the message selected in Message window.

<!-- block-1865 -->
HTTP / SIP Message

<!-- block-1869 -->
HTTP/SIP Message window

<!-- block-1870 -->
displays messages related to

<!-- block-1866 -->
HTTP and SIP.



<!-- sec-0464 -->
## Packet Capture Viewer

<!-- block-1873 -->
Item Description Detail Display detailed messages. Hex Display hex code. Pause Pause to display PPP messages. Clear Delete currently displayed messages. Filter Display filtered messages only. Export Export the displayed messages in *.txt file format. Vertical Display Detail and Hex screen vertically or horizontally. Column Setting Select columns to display. Filter Column Setting Configure columns of the filtered message. Message Window Display message at the top left. Filtered Message Display the filtered messages. Window Detail Message Display the detailed parameters of message selected in Message Window window. Hex Window Display hex code of the message selected in Message window.

<!-- block-1874 -->
Layer3 KPI



<!-- sec-0465 block-1875 -->
## Layer3 KPI window shows Layer3

<!-- block-1878 -->
messages by technology. Please



<!-- sec-0466 -->
## Layer3 KPI window shows Layer3

<!-- block-1886 -->
refer to corresponding

<!-- block-1881 -->
## technologies’ Features User Guide

<!-- block-1887 -->
provided separately.

<!-- block-1882 -->
5GNR

<!-- block-1883 -->
| Num | Description |
|---|---|
| 1 | 5GNR Information (MIB) |
| 2 | 5GNR SA Information (SIB1) |
| 3 | 5GNR SpCell Information (ReconfigwithSync) |
| 4 | 5GNR TDD UL-DL Configuration |
| 5 | 5GNR NSA RRC State |
| 6 | 5GNR NSA Status Information |
| 7 | 5GNR RRC State |
| 8 | 5GNR SA Status Information |
| 9 | 5GNR UE Capability |
| 10 | 5GNR Feature Sets |
| 11 | 5GNR SCG Mobility Statistics |
| 12 | 5GNR EPS Fallback Statistics |
| 13 | 5GNR Handover Statistics (Intra NR-HO) |



<!-- sec-0467 -->
## Layer3 KPI window shows Layer3

<!-- block-1890 -->
| Num | Description |
|---|---|
| 14 | 5GNR Handover Event Information |
| 15 | 5GNR SCell State |

<!-- block-1891 -->
LTE

<!-- block-1892 -->
| Num | Description |
|---|---|
| 1 | LTE User Global Cell ID setting |
| 2 | LTE Global Cell ID info |
| 3 | LTE information (SIB1) |
| 4 | LTE information (SIB13) |
| 5 | LTE RRC Timer Info |
| 6 | LTE RRC Connection Statistics |
| 7 | LTE UE Capability |
| 8 | LTE Handover / Load Balancing Info |
| 9 | LTE Handover Event Statistics |
| 10 | LTE Handover Statistics (intra LTE-HO) |
| 11 | LTE Handover Statistics (LTE <->WCDMA) |
| 12 | LTE Handover Statistics (LTE <->EVDO) |
| 13 | LTE CSFB Info |
| 14 | LTE CSFB Statistics (LTE<->WCMDA) |
| 15 | LTE CSFB Statistics (LTE<->GSM) |
| 16 | LTE SRVCC Statistics (LTE<->WCDMA) |
| 17 | LTE SRVCC Statistics (LTE<->GSM) |
| 18 | LTE CA SCell AddMod State |



<!-- sec-0468 -->
## Layer3 KPI window shows Layer3

<!-- block-1897 -->
NAS

<!-- block-1898 -->
| Num | Description |
|---|---|
| 1 | LTE EPS Session Management |
| 2 | LTE Mobile Connection Info |
| 3 | LTE QCI (QoS Class Identifier) Statistics |
| 4 | LTE Attach/Detach Info |
| 5 | 5GNR PDU Session Management |
| 6 | 5GNR SA Registration Statistics |
| 7 | 5GNR Network Slicing |

<!-- block-1899 -->
NB IoT

<!-- block-1900 -->
| Num | Description |
|---|---|
| 1 | NB IoT RRC Summary |



<!-- sec-0469 -->
## Layer3 KPI window shows Layer3

<!-- block-1905 -->
XCAL-Smart

<!-- block-1906 -->
## XCAL-Smart window displays the

<!-- block-1907 -->
## information related to XCAL-Smart

<!-- block-1908 -->
App or Android.



<!-- block-1909 -->
Item Description This window displays Smart App information messages. SmartApp Message List Check & control XCAL-Smart App installed in the devices connected to Smart App Status XCAL. Bluetooth Status Connect and scan Bluetooth device connected to test UE.



<!-- sec-0471 -->
## Layer3 KPI window shows Layer3

<!-- block-1914 -->
Item Description Smart Standalone Mode Configuring related options to Smart App Standalone Mode. Setting WiFi Scan List Scan WiFi network available to connect to device. WCDMA RF Info Display WCDMA RF information offered by Android. WiFi Info Display WiFi Network information connected to test UE. Android System Info Display Android System Information per slot in table. Table Android System Info Display Android system information per slot in graph. Graph Android System Info IP Display IP information of Android System Info. Addr Android Packet Capture Captures packet offered by Android.

<!-- block-1915 -->
Smart App Status



<!-- sec-0472 block-1916 -->
## Smart App Status window

<!-- block-1921 -->
displays and monitors the status

<!-- block-1917 -->
## of applications synced to each

<!-- block-1918 -->
test UE.



<!-- sec-0473 -->
## Smart App Status window

<!-- block-1924 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-1925 -->
| Item | Description |
|---|---|
| App Status per Mobile# | Display the version of application installed in smartphone and connection status. |
| WiFi On/Off | Transmit WiFi On/Off command. |
| Mobile Data Mode Over OS ver6.0.1 | Applicable for the smartphones in Android version after 6.0.1.<br>Turn On or Off mobile data. |
| Flight Mode Over ver4.2.2 | Transmit airplane mode command.<br>Applicable for the smartphones in Android version after 4.2.2. |
| VQML | Display the version of VQML installed in smartphone.<br>Install and update VQML. |
| Flight Mode Before OS ver4.2.1 | Transmit airplane mode command.<br>Applicable for the smartphones in Android version before 4.2.2. |
| Mobile Number Check | Display port# synced to the test UE on the XCAL-Smart app. |
| Power Off Over OS ver5.0.1 | Turn off the smartphone in Android version after 5.0.1. |
| Command | Transmit the command of the button (Power Key & Mute (Toggle)) to the test UE. |
| Select/Unselect All | Select or unselect all mobiles. |
| App Uninstall | Uninstall the installed Smart App in test UE. |
| Clear Mobile Dump Log | Delete dump log in test UE. |
| Get Exception | Export the exception files of XCAL-Smart. |
| Mobile Reset | Transmit mobile reset command. |
| Restart | Reboot the test UE. |
| App Install/Update | Install/Update XCAL-Smart with the selected apk file. |



<!-- sec-0474 -->
## Smart App Status window

<!-- block-1930 -->
Autocall KPI

<!-- block-1931 -->
## Autocall KPI shows KPIs related to

<!-- block-1932 -->
## Autocall such as Ping, IPerf, MOS,

<!-- block-1933 -->
or etc.

<!-- block-1934 -->
Ping & TraceRT

<!-- block-1935 -->
## Ping & Trace RT includes the

<!-- block-1936 -->
## information related to Ping

<!-- block-1937 -->
Autocall.

<!-- block-1938 -->
Item Description Ping Status Displaying Ping test related information such as RTT Time.



<!-- block-1943 -->
Item Description TraceRT Status Showing TraceRT status.



<!-- sec-0476 -->
## Smart App Status window

<!-- block-1947 -->
IPerf IPerf includes the information

<!-- block-1948 -->
related to IPerf Autocall.



<!-- block-1944 -->
Item Description IPerf Statistics Display Ping status when testing IPerf Autocall.



<!-- sec-0478 -->
## Smart App Status window

<!-- block-1951 -->
| Item | Description |
|---|---|
| IPerf Statistics | Display Ping status when testing IPerf Autocall. |
| IPerf Graph | Display the related KPIs to IPerf Autocall test in graph.<br>Iperf’s Delay Jitter & Packet Loss Rate values are Not visible for TCP mode but are visible for UDP mode in User Defined Window. |



<!-- sec-0479 block-1952 -->
## MOS

<!-- block-1953 -->
MOS menu monitors MOS(Mean Opinion Score) data in graph and statistics window.

<!-- block-1954 -->
| Item | Description |
|---|---|
| MOS Graph (Count) | Display MOS results by MOS test counts Delay, Estimated R-Factor, or etc. in real-time. |
| MOS Graph (Call) | Display MOS results, Delay by call count in real-time. |



<!-- sec-0480 -->
## MOS

<!-- block-1959 -->
| Item | Description |
|---|---|
| MOS PDF | Display MOS result statistics in PDF graph. |
| MOS CDF | Display MOS result statistics in CDF graph. |
| MOS Signal Graph | Display MOS wave pattern in time order by synchronizing to critical RF parameters. |
| PESQ Information | Display the information offered by PESQ Algorithm. |



<!-- sec-0481 -->
## MOS

<!-- block-1964 -->
| Item | Description |
|---|---|
| MOS Wave Format | Display both reference and original sound source in one window. |
| MOS Statistics | Display MOS statistics per mobile. |
| LCG/SCG MOS Result | Display MOS result by LCG/SCG. |
| MOS Total | Display min, max, average, current value of each mobile in one window. |



<!-- sec-0482 -->
## MOS

<!-- block-1969 -->
| Item | Description |
|---|---|
| Mouth To Ear Delay | Display delay information for each mobile. |
| POLQA Information | Display the information offered by POLQA Algorithm. |



<!-- sec-0483 block-1970 -->
## VoIP

<!-- block-1971 -->
VoIP includes the information related to VoIP Autocall.

<!-- block-1972 -->
| Item | Description |
|---|---|
| VoIP Statistics | Display VoIP statistics such as MOS, Packet Loss Count. |



<!-- sec-0484 -->
## VoIP

<!-- block-1977 -->
| Item | Description |
|---|---|
| RTP Info | Display RTP info such as Packet Loss Count, Packet Loss (%), RTP Dis order Count in graph |
| RTP Statistics | Display RTP related statistics. |
| VoIP Statistics (Uplink Meas) | Display VoIP statistics for Uplink measurement such as MOS, Packet Loss Count. |



<!-- sec-0485 -->
## VoIP

<!-- block-1982 -->
| Item | Description |
|---|---|
| SIP Status | Display SIP message status. SIM Number is displayed in description. |
| SIP Fail Status | Display SIP Fail Error Code and Count. |
| Codec Statistics | Display Codec statistics. |



<!-- sec-0486 -->
## VoIP

<!-- block-1987 -->
| Item | Description |
|---|---|
| TBCP Status | Display TBCP Status. |
| MCPTT Status | Display MCPTT Status. |
| K-MCPT API Status | Display K-MCPT API Status. |



<!-- block-1988 -->
'Item Description' 세부 정보를 보여주며, 'TBCP Status'는 TBCP 상태를 표시합니다, 'MCPTT Status'는 MCPTT 상태를 표시하고, 'K-MCPT API Status'는 K-MCPT API 상태를 표시합니다.



<!-- sec-0488 -->
## VoIP

<!-- block-1992 -->
YouTube

<!-- block-1989 -->
| Item | Description |
|---|---|
| YouTube Play Info Graph | Display the graph of Buffered Rates Info with respect to Time. |



<!-- block-1995 -->
Item Description YouTube Buffering Display the Buffer statistics of YouTube video played such as Total Statistics buffering Time and Count. YouTube Play Info Display the play info such as Duration, Downloaded Rate, Reproduction Time etc.



<!-- sec-0490 -->
## VoIP

<!-- block-2000 -->
Item Description YouTube Buffering Total Display the number of time Buffering occurred based on duration like 0~1 sec, Over 9 sec. YouTube play quality Display the play quality and duration for which the video was played in statistics that quality with Timestamp and count.



<!-- sec-0491 block-2001 -->
## TWAMP

<!-- block-2002 -->
Item Description TWAMP Status Display the information of packet transfer such as packet Number, Packet Length, Time, Jitter etc.



<!-- block-2007 -->
TWAMP Data Rate Graph



<!-- block-2008 -->
Item Description



<!-- sec-0494 -->
## TWAMP Jitter Graph Display the graph for FWD Jitter, SWD Jitter & NwRTD Jitter.

<!-- block-2009 -->
TWAMP Jitter Graph Display the graph for FWD Jitter, SWD Jitter & NwRTD Jitter.

<!-- block-2010 -->
'TWAMP_JitterGraph(Mobile)'라는 제목의 그래프와 데이터를 보여주며, 세 개의 그래프가 FWD, SUMMED, FeededTED로 나뉘어 있습니다. 하단에는 'Packet Name'과 'Jitter' 값을 나타내며, 각각의 패킷 번호와 그에 대한 Jitter 값을 포함하고 있습니다.



<!-- sec-0495 -->
## Display the graph of Throughput with respect to Round-trip Latency.

<!-- block-2011 -->
Display the graph of Throughput with respect to Round-trip Latency.

<!-- block-2012 -->
'TVAMP Data Rate Graph (Model:1)'라는 제목의 그래프를 보여주며, 녹색 선이 상승하고 있습니다. 그래프의 Y軸은 'TheY'로 표시되어 있으며, X軸은 '1910591236079 [M41]'과 '1910591232550 [M423



<!-- sec-0496 block-2017 -->
## Status Bar

<!-- block-2018 -->
The status bar is located at bottom of XCAL window and displays the status of COM port, Baud Rate, MIN number, GPS connection status, logging status.

<!-- block-2019 -->
Item Description Slot Status Slot is not boot. Slot is boot. Phone Status XCAL recognizes as test UE is not connected since the corresponding mobile port is not selected in [Port Setting] window. Serial communication between XCAL and test UE is having failed due to the following reasons.  The port between XCAL and test UE is set successfully. Test mobile number or Mobile# appears when successfully connected. GPS Status



<!-- sec-0497 -->
## Status Bar

<!-- block-2024 -->
| Item | Description |
|---|---|
| No GPS | XCAL recognizes that GPS is not connected since the corresponding GPS port is not selected in [Port Setting] window. |
|  | GPS connection is being attempted as of now. OR No exact GPS location information is received from satellite. |
| GPS Alarm | GPS connection attempt is failed. |
| [E127.1243, N37.3881, 85.0m] | GPS connection attempt succeed. Monitoring Data - Statistics/Status – GPS Status. |



<!-- sec-0498 -->
## Status Bar

<!-- block-2028 -->
This chapter explains how to configure external devices (mobile station, GPS, Scanner, etc.) that are connected to XCAL SW.

<!-- block-2029 -->
XCAL supports measurement with up to Six(6) devices at the same time.

<!-- block-2030 -->
The status of test UE and GPS connection can be monitored in the Status Bar at the bottom of XCAL program.

<!-- block-2031 -->
Before you begin port setting, check the USB Setting of test mobile phone. USB Setting in mobile phone varies depending on mobile phone models.

<!-- block-2032 -->
The USB Setting of test mobile phone and Data Port setting which is configured during configuring port in XCAL (in Mobile Alias Setting window) should correspond.

<!-- block-2033 -->
For port configuration for each technology, refer to corresponding technologies’ Features User Guide provided separately.

<!-- block-2034 -->
The status bar in the main window allows you to monitor the connection and configuration status of test UE and GPS.

<!-- block-2035 -->
The detailed configuration options are explained in the User Interface chapter. See Basic Menu – Setting – Port Setting .



<!-- sec-0499 block-2036 -->
## Auto Port setting

<!-- block-2037 -->
XCAL supports Auto-port setting. If the user connects the test device, the device will be automatically detected and displayed.

<!-- block-2038 -->
Once the device is connected successfully, these steps are no longer necessary because XCAL will proceed with the port setting as before by itself.

<!-- block-2039 -->
1. Go to Menu-Setting-Port setting or click Port icon in the Icon bar.



<!-- sec-0500 -->
## Auto Port setting

<!-- block-2044 -->
2. The connected device to PC via USB is automatically detected and shown at the right in Port setting screen.

<!-- block-2045 -->
3. Drag the detected device to Mobile# and drop.



<!-- block-2046 -->
Post Settings 창을 보여주며, Mobile1(SHANORSW318BAP)와 Mobile2(SF68223)가 선택되어 있습니다. 두 모바일 장치의 인터페이스와 설정이 표시되며, Mobile2(XCAL-Smart)가 드래그 앤 드롭된 목록에 추가되었습니다. 모바일 리스트에는 LINEWE_NAME_9



<!-- sec-0502 -->
## Auto Port setting

<!-- block-2047 -->
4. The corresponding Mdm/Net Adpt., AT Port, ADB Device for the selected mobile alias are automatically configured.

<!-- block-2048 -->
5. Click OK.



<!-- sec-0503 block-2049 -->
## Configuring Mobile port manually (In Mobile

<!-- block-2059 -->
Alias Setting window)

<!-- block-2050 -->
The manual port setting is available as follows.

<!-- block-2051 -->
Mobile ports are configured in accordance with the chipset type of test UE.

<!-- block-2052 -->
XCAL provides the UE setting (Mobile Alias) of LTE Qualcomm QMICM, LTE Qualcomm Smart, LTE Samsung Smart, 5GNR Qualcomm Smart, 5GNR Samsung Smart Chipset as default.

<!-- block-2053 -->
In Mobile Alias Setting window, you may newly configure, edit, and remove the mobile port information.

<!-- block-2054 -->
icon from Icon bar or go to Menu bar – Setting – Port Setting.

<!-- block-2055 -->
1. Click Port

<!-- block-2056 -->
2. Port Setting window appears, select the checkbox of Mobile#, and click Mobile Alias Setting button next to Interface of Mobile# setting.



<!-- block-2062 -->
Post Setting 창을 보여주며, 모듈 목록에 'Modulde3(SHARH00WS03BAP)'와 'Modulde2(SFH2255)'가 선택되어 있습니다. 'GGBR-QC_Smart->' 모듈은 총 4개의 모듈 중 하나로, 'Modulde2'가 선택되어 있습니다. 오른쪽에는 'GPS



<!-- sec-0505 -->
## Configuring Mobile port manually (In Mobile

<!-- block-2063 -->
To edit existing mobile port setting, double-click the Mobile Alias name in Mobile Alias tab at the left side of Port Setting window.



<!-- block-2064 -->
'Port Settings' 창을 보여주며, 'SGNB_HidlCom'와 'LTE_Mediatel' 등 다양한 모듈과 스캐너 정보를 나타내고 있습니다. 모듈 목록에는 'Mobile1(SHARROWS318BAP)', 'Mobile2(SFH2225)', 'Mobile3', 'Mobile4', 'Mobile5', 'Mobile6', 'Mobile7' 등이 있으며

<!-- block-2065 -->
### 3. Mobile Ailas Setting window appears.



<!-- block-2070 -->
모바일 앨리스 설정 화면을 보여주며, 'SGNB-QC_Smart_capture'와 'LTE-QC_QICHCH_Default' 등 다양한 인터페이스 설정을 나타내며, 'Interface' 부분에 'SGNB-Qualcomm'을 선택하고 'Chip Type'가 '5GNR-Qualcomm'으로 설정되어 있습니다. 로그록업은 'Default_Recommend'으로



<!-- sec-0508 -->
## 4. Select an existing default setting for mobile chipsets by double-clicking a mobile alias name in Mobile Alias tree at the left side of Mobile Alias Setting window.

<!-- block-2071 -->
4. Select an existing default setting for mobile chipsets by double-clicking a mobile alias name in Mobile Alias tree at the left side of Mobile Alias Setting window.

<!-- block-2072 -->
'5GHR-QC_Smart_Default'가 선택되어 있으며, '5GHR-Samsung'과 'LTE-Comm(FFD)'가 나란히 있습니다. 'LTE-Comm'은 'Qualcomm'과 'LTE-QC_QICHIM_Default'가 선택되어 있으며, 'LTE-SS_Samsung(Default)'가 선택되어 있습니다.



<!-- sec-0509 -->
## 3. Mobile Ailas Setting window appears.

<!-- block-2073 -->
If you want to create a new mobile port alias, enter an Interface name in entry field, complete the setting and click Add/Edit button. Interface names are saved and will be able to be re-used for another mobile port setting.



<!-- sec-0510 block-2074 -->
## 5. Click OK.

<!-- block-2075 -->
### Configuring Mobile port manually (In Port

<!-- block-2076 -->
### Setting window)

<!-- block-2077 -->
Serial communication of external devices such as test UE, GPS, Scanner etc. connected to XCAL are configured in the Port Setting window.

<!-- block-2078 -->
1. Once mobile port configuration is done in Mobile Alias Window by clicking OK button , XCAL returns to Port Setting window.



<!-- block-2083 -->
항공기의 포트 설정 화면을 보여주며, 'Mobile Ables'와 'Mobile List'가 표시되어 있습니다. 화면에는 'SGRR-HiCallDefault', 'SGRR-Hisi_Smart_Default', 'SGRR-Hisi_Smart_Default(v3)', 'SGRR-Mediatek', 'SGRR-HTK_Smart_Default', 'SGRR-Qualcomm', 'SGRR-QC



<!-- sec-0512 -->
## Setting window)

<!-- block-2084 -->
2. Select Port Setting Alias tab at the top left corner and enter a port setting alias name in Interface entry field.



<!-- block-2085 -->
'Phone Model' 탭에서 'Port Setting Alias'와 'Mobile Alias'가 표시되어 있으며, 'Port Setting Alias'에는 'SS Smart'와 'TestI'가 있습니다. 'Interface'라는 부분은 빨간색으로 둘러싸여 있으며, 'Add/Ede'와 'Del' 버튼이 있습니다. 'Undo' 버튼도 보입니다.



<!-- sec-0514 -->
## Setting window)

<!-- block-2086 -->
3. Select the checkbox of Mobile# to activate mobile port. Select the pre-configured mobile port alias name by clicking the combo box of Mobile – Interface or in Mobile Alias tab. button in the lower left corner configures the corresponding Mdm/Net

<!-- block-2087 -->
Adpt., AT Port, ADB Device for the selected mobile alias automatically.

<!-- block-2088 -->
4. Select the USB Serial Port of the mobile in DM Port.

<!-- block-2089 -->
5. Click Add/Edit button in the lower left corner to add the setting with the pre-configured Interface name. Make sure the port setting is saved in Port Setting Alias tree.

<!-- block-2090 -->
The Undo button re-does the previous job, and Del button deletes the selected port setting alias.



<!-- block-2095 -->
'Port Setting' 화면을 보여주며, 'Mobile1(SM8150-SDX50H)'가 선택되어 있습니다. 'Port Setting Alias'는 'QC_5G_Smart'로 설정되어 있으며, 'Interface'는 'QC_5G_Smart'로 표시되어 있습니다. 'Set PortWizard', 'Network', 'Device Manager', 'Phone Information', 'Packet Module', 'Enable



<!-- sec-0516 block-2096 -->
## 6. Click OK.

<!-- block-2097 -->
7. Once port setting is completed, XCAL main Menu changes in accordance with the configured UE type.



<!-- sec-0517 -->
## 6. Click OK.

<!-- block-2111 -->
S tarting/Stopping Logging

<!-- block-2100 -->
Signal messages and packet data collected during field test are saved in log file both manually and automatically. Logging is to save the collected measurement data as log file.

<!-- block-2101 -->
At least one mobile port must be configured before beginning logging.

<!-- block-2102 -->
Log files are saved in the directory where the XCAL program files are saved in as default.

<!-- block-2103 -->
To edit the options for log files, go to the main Menu bar Setting Log File Setting. – –



<!-- sec-0518 block-2104 -->
## Manual Logging

<!-- block-2105 -->
Manual logging collects and saves Network and System information except call test data manually.



<!-- block-2106 -->
'이미지에 보이는 글자'로 이루어져 있습니다.



<!-- sec-0520 -->
## Manual Logging

<!-- block-2107 -->
1. Click Logging button in Icon bar or go to main Menu bar File Logging – – On/Off.

<!-- block-2108 -->
2. Save Logging File window appears.



<!-- block-2114 -->
'Save logging file (Free Space: 2642822.2 MB)'라는 창이 열려 있으며, 'folder 09'에 'No items match your search.'라는 메시지가 표시되어 있습니다. 파일 이름은 'DR091112133.dmm'로, 'Logging files (*.dm, *.scn)' 형식으로 저장하고, 'Save' 버튼이



<!-- sec-0522 -->
## Manual Logging

<!-- block-2115 -->
3. Designate a directory where the log file is to be saved.

<!-- block-2116 -->
4. Click on the Save button.

<!-- block-2117 -->
icon once again.

<!-- block-2118 -->
5. To stop logging manually, click Logging



<!-- sec-0523 block-2119 -->
## Autocall Logging

<!-- block-2120 -->
XCAL generates and terminates call tests of various types based on pre-specified call scenarios automatically. Multiple call types are available for AutoCall test of XCAL such as Voice, FTP, HTTP, Ping, YouTube, Iperf etc. AutoCall scenario should be pre-configured for each call type.

<!-- block-2121 -->
This sub-chapter guides you how to configure AutoCall scenarios for different call types and start and terminate call tests automatically.

<!-- block-2122 -->
Call types vary depending on License Key type.



<!-- sec-0524 block-2123 -->
## Configuring AutoCall Sceanrio (By Call Type)

<!-- block-2124 -->
Before you start AutoCall test, AutoCall scenario for each call type should be pre- configured in advance. Basic call scenario conducts AutoCall test for one single call type. Multi call scenario (Multi Session and Multi-RAB) conducts AutoCall test for more than one call type using the pre-configured basic call scenarios.

<!-- block-2125 -->
AutoCall scenario is configured, edited, deleted in AutoCall Scenario Setting window opening from main Menu bar File AutoCall Start or clicking AutoCall icon from – – Icon bar.



<!-- sec-0525 block-2130 -->
## Configuring Basic Call Scenario

<!-- block-2131 -->
Click Create New Scenario icon in AutoCall Scenario Setting window.

<!-- block-2132 -->
Single call scenario processes AutoCall test call by call.



<!-- block-2133 -->
'AutoCallScenario Setting' 화면을 보여주며, 'AutoCall Alias' 설정에 'Multi-Call'이 선택되어 있습니다. 'Multi-Call Scenario'은 'Idle', 'Setup', 'T.Setup', 'Traffic', 'Call', 'Total' 세부사항을 나타내며, 'app-FTP (App_FTP)/app-HTTP (App_HTTP)'가 등록되어 있습니다. 'AutoCall logging



<!-- sec-0527 block-2134 -->
## 1. AutoCall Setup window appears.

<!-- block-2135 -->
'AutoCall Setup' 창을 보여주며, 'Voice' 분야에 여러 음성 케이스가 나열되어 있습니다. 'Scenario Name'은 'Voice'로 설정되어 있으며, 'Auto Call' 설정에서 'AutoCallType Selection'은 'Voice'로, 'AutoCallSetting'은 'Multi Set'으로 설정되어 있습니다. 'Call Type'은 'Multi Set'으로, 'Destination



<!-- sec-0528 -->
## 1. AutoCall Setup window appears.

<!-- block-2136 -->
2. Enter a new scenario name in the Scenario Name entry field.

<!-- block-2137 -->
Once a call scenario is created with the configured scenario name, it is stored in AutoCall Scenario Alias list and can be used for the other call tests.



<!-- sec-0529 -->
## 1. AutoCall Setup window appears.

<!-- block-2142 -->
3. Select Test type in the middle of screen (Data, SMS, XCAL-Smart, Voice), select sub- autocall type in Autocall Type Selection combo box, and configure the call scenario.



<!-- block-2143 -->
Autocall Type Selection: Voice, Common; Autocall Setting: Call Type: Multi Set, Destination: None, Dialdigit: None, Receive Only Dialdigit: unchecked, Success Time: 0, Alternation: empty.



<!-- sec-0531 -->
## 1. AutoCall Setup window appears.

<!-- block-2144 -->
4. Configure the timer option at the top left.



<!-- block-2145 -->
'Auto Call' 설정을 나타내며, Idle Time 15, Setup Time 70, T.Setup Time 30, Total Setup 100, TrafficTime 100, Call Count 1, Total Time(sec) 0을 나타내며, Auto Call 체크박스가 첫 번째로 표시되어 있습니다.



<!-- sec-0533 -->
## 1. AutoCall Setup window appears.

<!-- block-2158 -->
Option

<!-- block-2159 -->
Description



<!-- sec-0534 block-2146 -->
## Idle Time

<!-- block-2147 -->
Waiting time in Idle mode between call attempts. (unit: sec) Time interval between calls.



<!-- sec-0535 block-2148 -->
## Setup Time

<!-- block-2149 -->
Maximum allowance time to connect call to network after Idle Time end and call attempt. (unit: sec)



<!-- sec-0536 block-2150 -->
## T.Setup Time

<!-- block-2151 -->
Maximum time to connect to application server after establishment of PPP connection. This field is valid for packet data service applications. (unit: sec)



<!-- sec-0537 block-2152 -->
## Total Setup

<!-- block-2153 -->
(unit: sec) Setup time plus T.Setup time.

<!-- block-2154 -->
* Applies for only FTP & HTTP Call.

<!-- block-2155 -->
### Traffic Time



<!-- sec-0538 -->
## Traffic Time

<!-- block-2162 -->
Session maintenance time to determine call success after session is opened. (unit: sec)

<!-- block-2173 -->
Call Count

<!-- block-2163 -->
Repeat counts each call that Idle / Setup(T.Setup) / Traffic Time

<!-- block-2174 -->
Total Time (sec)

<!-- block-2164 -->
Enter more than the time of (Idle Time + Setup Time (+T.Setup Time) + Traffic Time) (unit: sec)

<!-- block-2175 -->
[Time diagram for Voice calls]



<!-- block-2165 -->
'Idle Time', 'Setup Time', 'Traffic Time'의 세 부분으로 나뉘며, 'Start Idle'에서 'End Traffic'까지의 과정을 나타내며, 'Start Traffic'에서 'Start Origination' 사이의 'Setup Time'가 가장 짧은 시간을 차지합니다.



<!-- sec-0540 -->
## [Time diagram for Data calls]

<!-- block-2166 -->
[Time diagram for Data calls]

<!-- block-2167 -->
'Start Idle'에서 'Finish FTP upload or download'까지의 전체 설정 시간을 나타내며, 이 시간은 사용자의 선택에 따라 달라집니다. 'Idle Time'은 시작 시 Idle 상태를 나타내며, 'Setup Time'은 PPP 시작 시점을 나타냅니다. 'Setup Time'은 'Connect PPP'와 'T_SetupTime' 사이에 위치하며, 'T_SetupTime'은 PPP 연결



<!-- sec-0541 -->
## Traffic Time

<!-- block-2168 -->
5. Configure the rest of common call options at the lower left.



<!-- block-2169 -->
'Attach / Detach in Idle', 'Start Condition', 'Enable logcat', 'WiFi Setting', 'Network Entry', 'WiFi On/Off', 'Custom IP Packet Size', 'Random Idle Time' 중 'Network Entry', 'Custom IP Packet Size', 'Random Idle Time'가 선택되어 있으며, 나머지 항목은 비활성화된 상태입니다.



<!-- sec-0543 -->
## Traffic Time

<!-- block-2170 -->
Option Description Attach/Detach in Idle Start Condition



<!-- sec-0544 -->
## Traffic Time

<!-- block-2178 -->
| Option | Description |
|---|---|
| Enable logcat | Collect logcat during the Autocall. |
| Network Entry | To run the process of getting IP. |
| WiFi On/Off | Turn on/off WiFi during Idle Start, Setup Start, Traffic Setup Start, Traffic Start, Release Start in configured time. |
| Custom IP Packet Size | Set the IP packet size for each scenario.<br>For voice calls, it is fixed at Full packet. |
| Random Idle Time | Set Idle Time to random |



<!-- block-2179 -->
'Start Cond'에서 'Collect logcat during the Autocall.'을 선택할 수 있으며, 'Enable logcat' 옵션을 활성화할 수 있습니다. 'Network Entry'은 IP 설정을 수행합니다. 'WiFi On/Off'은 Idle Start, Setup Start, Traffic Setup Start, Traffic Start, Release Start 등에서 설정된 시간 내에 Wi-Fi를 켜거나 끄는 기능입니다. '



<!-- sec-0546 -->
## Traffic Time

<!-- block-2180 -->
6. Click Add/Edit button in the lower left corner to add the setting with the pre- configured Scenario Name. Make sure the new call scenario is saved in AutoCall Alias tree.



<!-- block-2185 -->
'AutoCall Scenario Setting' 화면을 보여주며, 'AutoAlias' 탭에서 'AutoCall Alias'가 선택되어 있습니다. 목록에는 'Voice', 'App', 'All Scenario'의 항목들이 있으며, 'Voice_Common'과 'FTP_DL(App_FTP)' 등이 포함되어 있습니다. 하단에는 'Mobile1'과 'Mobile2'의 반복 횟수가 1000



<!-- sec-0548 block-2186 -->
## 7. Click OK.

<!-- block-2187 -->
### Configuring Multi Session Scenario

<!-- block-2188 -->
Multi Session scenario processes Autocall test for up to 5 calls in parallel based on the basic call scenarios pre-configured in AutoCall Setup window. Up to 5 sessions for different call types can be assigned and processed simultaneously. As an exceptional case, the call type of Data cannot be processed together with the other call types at the same time.



<!-- sec-0549 block-2189 -->
## 1. Click Create New Multi-Session Scenario icon in AutoCall Scenario Setting window.

<!-- block-2190 -->
'AutoCallScenario Setting' 탭에서 'AutoCall Alias' 설정을 보여주며, 'Voice', 'App', 'AllScenario' 세부 항목을 포함하고 있습니다. 'Voice' 항목에는 'LONGJ(Voice_Common)', 'Voice_Common(Voice_Common)' 등이, 'App' 항목에는 'FTP_DL(AppFTP)', 'FTP_UL(AppFTP)', 'PING(App_Ping)', 'YouTube(App_YouTube)'

<!-- block-2191 -->
### 2. Multi-Session Scenario Edit window appears.



<!-- sec-0550 -->
## 3. AutoCall Alias field lists all AutoCall scenarios pre-configured in AutoCall Setup window. Detailed information of each scenario is displayed in the table at the bottom if clicking an AutoCall scenario in the list.

<!-- block-2196 -->
'Multi-Call Setting' 창을 보여주며, 'Multi Session Alias'와 'AutoCall Alias' 및 'App' 세부 항목을 포함하고 있습니다. 'Multi Session' 항목에는 'testmultisession'과 'App(app-FTP(App_FTP))'와 'App(app-FTPNTIT (App_FTP NTIT)'가 있습니다. 'AutoCall Alias' 항목에는 'Voice'와 여러

<!-- block-2197 -->
3. AutoCall Alias field lists all AutoCall scenarios pre-configured in AutoCall Setup window. Detailed information of each scenario is displayed in the table at the bottom if clicking an AutoCall scenario in the list.



<!-- sec-0551 -->
## 2. Multi-Session Scenario Edit window appears.

<!-- block-2198 -->
4. Enter a Multi Session call scenario name in Scenario Name entry field. Drag and drop an AutoCall scenario from AutoCall Alias list at the lower left to each Session# at the top right in order. Up to 5 scenarios can be assigned to the Session Slot. To remove the selected scenario in Session, double-click the scenario.



<!-- block-2199 -->
Multi-Call Setting 창을 보여주며, Multi-Session Alias, AutoCall Alias, App AST 세부 정보를 포함하고 있습니다. 'testmultisession'은 App(App_APP-FTP)와 App(app_APP-FTP RT)로 구성되어 있으며, Scenario Name에 Session1부터 Session5까지의 설정이 있습니다. AutoCall Alias에는 '123 (Voice_QC-VolTE)', 'TEST_Alternation (



<!-- sec-0553 -->
## 2. Multi-Session Scenario Edit window appears.

<!-- block-2200 -->
5. Select the checkboxes of the rest of the options if necessary.



<!-- block-2205 -->
'Autocall with Network Entry', 'Terminate Ping synchronized with other app.', 'Use the Trafficsetup & Traffic time of each scenario', 'Custom IP Packet Size', 'LTE BSE(AWT 700A)', 'Enable Logcat', 'Attach / Detach in Idle', 'On to OffTime 10 Sec', 'Cmd Type ADB', 'Only First Call' 등의 설정 옵션을 보여주며, 'Attach



<!-- sec-0555 -->
## 2. Multi-Session Scenario Edit window appears.

<!-- block-2206 -->
6. Click Add/Modify button in the top right corner to add the setting with the pre- configured Scenario Name. Make sure the new Multi Session call scenario is saved in Multi-Session Alias tree at the top left.

<!-- block-2207 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-2208 -->
7. Click OK, and the window turns back to AutoCall Scenario Setting window showing the new Multi Session scenario is adding in AutoCAll Alias tab.



<!-- block-2209 -->
AutoCall Scenario Setting 창을 보여주며, 'test'가 MultiSession Scenario Name으로 설정되어 있습니다. 'test'는 FTP_SL(App FTP_SL), FTP_IA(AppFTP), PING(AppPing) 및 YouTube(App_YouTube)를 포함하고 있습니다. Voice COMMON(Voice_Common)과 App_App(FFTP_SL, FTP_IA, PING, YouTube)가 목록에 나와 있으며, ALL Scenario로 Voice_Common, LONG(V



<!-- sec-0557 block-2210 -->
## Configuring Multi-RAB Scenario

<!-- block-2211 -->
Multi-RAB scenario processes Autocall test for both voice and data calls simultaneously based on the basic call scenarios pre-configured in AutoCall Setup window. The two calls proceed while the second call starts at the point when the first call’s Traffic Start is started. Now, You



<!-- sec-0558 -->
## Configuring Multi-RAB Scenario

<!-- block-2216 -->
can perform Voice and YouTube autocall together by using Mute function in Advanced setting window of YouTube autocall setting.



<!-- block-2217 -->
'Traffic Start'에서 'Idle Start'로 시작하고, '1st Call'이 'Call End'에 이어 '2nd Call'이 'Call End'로 끝나며, 'Idle Start'와 'Call End'가 중간에 위치하고 있습니다.



<!-- sec-0560 -->
## Configuring Multi-RAB Scenario

<!-- block-2218 -->
1. Click Create New Multi-RAB Scenario icon in AutoCall Scenario Setting window.



<!-- block-2219 -->
'AutoCallScenario Setting' 탭을 보여주며, 'AutoCall Alias'를 클릭한 상태입니다. 'AutoCall Alias'는 'Voice', 'App', 'AllScenario' 세부 항목으로 나누어져 있으며, 'Voice' 항목에는 'Voice_Common', 'Voice_Common(Voice_Common)' 등이, 'App' 항목에는 'FTP_DL(App_FTP)', 'FTP_App(App_FTP)',



<!-- sec-0562 block-2220 -->
## 2. Multi-RAB (CS+PS) Scenario Edit window appears.

<!-- block-2221 -->
'Multi Call Setting' 창을 보여주며, 'Multi RAB Alias (PFS)' 탭이 활성화되어 있습니다. 창에는 'Scenario Name' 입력란, 'Add/Modify' 버튼, '1st Call'과 '2nd Call'의 타입 선택, 'AutoCall Alias'와 'All Scenario' 목록이 포함되어 있습니다. 'AutoCall Alias'에는 'Voice', '



<!-- sec-0563 -->
## 2. Multi-RAB (CS+PS) Scenario Edit window appears.

<!-- block-2222 -->
3. Enter a Multi-RAB call scenario name in Scenario Name entry field.

<!-- block-2223 -->
4. AutoCall Alias field lists all AutoCall scenarios pre-configured in AutoCall Setup



<!-- sec-0564 -->
## 2. Multi-RAB (CS+PS) Scenario Edit window appears.

<!-- block-2228 -->
window. Detailed information of each scenario is displayed in the table at the bottom of AutoCall Alias field if clicked on an AutoCall scenario in the list.

<!-- block-2229 -->
5. To configure the 1st call, select a call type and corresponding call scenario from the combo boxes of 1st Call Type. Detailed information of the selected scenario is displayed in the table at the bottom of the 1st Call field.

<!-- block-2230 -->
6. To configure the 2nd call, select a call type and corresponding call scenario from the combo boxes of 2nd Call Type. Detailed information of the selected scenario is displayed in the table at the bottom of the 2nd Call field.

<!-- block-2231 -->
7. Configure the rest of the options if necessary.

<!-- block-2232 -->
8. Click the Add/Modify button in the top right corner to add the setting with the pre- configured Scenario Name. Make sure the new Multi-RAB call scenario is saved in Multi RAB Alias tree at the top left.



<!-- block-2233 -->
'Multi RAB Alias' 설정 창을 보여주며, 'Voice and FTP'가 선택되어 있고, 'Add/Modify' 버튼이 활성화되어 있습니다. 1st Call은 'Voice'로 설정되어 있으며, LDONG (Voice_Common)으로 설정되어 있습니다. 2nd Call은 'APP'로 설정되어 있으며, FTP_DL (App_FTP)로 설정되어 있습니다. 1st Call의



<!-- sec-0566 -->
## 2. Multi-RAB (CS+PS) Scenario Edit window appears.

<!-- block-2234 -->
9. Click OK, and the window turns back to AutoCall Scenario Setting window showing the new Multi RAB scenario is added in AutoCall Alias tab.



<!-- block-2235 -->
'AutoCall Scenario Setting' 화면을 보여주며, 'AutoCall Alias' 탭에서 'Multi Session'과 'Multi RAB'가 선택되어 있습니다. 'test' 아래에는 'App(FTP_DL (App_FTP))', 'App(FTP_DL (App_FTP))', 'App(FTP_DL (App_Ping))', 'App(PTPING (App_Ping))', 'App(YouTube (



<!-- sec-0568 block-2240 -->
## Configuring Group Call Scenario

<!-- block-2241 -->
Group Call scenario processes autocall test for both types of Voice and data calls based on basic call scenario from pre-configured in Autocall Setup window. You can run up to 100 Autocall scenarios in a Group call.



<!-- sec-0569 block-2242 -->
## icon in AutoCall Scenario Setting window.

<!-- block-2243 -->
### 1. Click Create New Group call Scenario

<!-- block-2244 -->
'AutoCallScenario Setting' 탭을 보여주며, 'AutoCall Setting Alias', 'Auto Alias', 'Autocall Alias' 세부 항목을 포함하고 있습니다. 'Voice' 항목에는 'LONGIC(Voice_Common)'와 'Voice_Common(Voice_Common)'이 있습니다. 'App' 항목에는 'FTP_DL(App_FTP)', 'FTP_App(App_FTP)', 'FTP_PIII(App_Ping)', 'PING



<!-- sec-0570 block-2245 -->
## 2. Group Call Edit window appears.

<!-- block-2246 -->
'Multi Call Setting' 창을 보여주며, 'Group Alias'와 'AutoCell Alias' 두 부분을 포함하고 있습니다. 'Group Alias'에는 'Group1 - FTP'와 'testgroupcall' 두 그룹이 있으며, 'testgroupcall'은 'Voice(voice_orgI {Voice_Common})'와 'App(app-FTP {App_FTP})'를 포함하고 있습니다. 'AutoCell Alias'는



<!-- sec-0571 -->
## 2. Group Call Edit window appears.

<!-- block-2247 -->
3. AutoCall Alias field lists all AutoCall scenarios pre-configured in AutoCall Setup window. Detailed information of each scenario is displayed in the table at the bottom of AutoCall Alias field if clicked on an AutoCall scenario in the list.

<!-- block-2248 -->
4. Enter a Group call scenario name in Scenario Name entry field.

<!-- block-2249 -->
5. To configure, Drag and drop an AutoCall scenario from AutoCall Alias list at the lower left to each scenario field. You can add up to 100 scenarios.



<!-- sec-0572 -->
## 2. Group Call Edit window appears.

<!-- block-2254 -->
6. Configure Repeat count.

<!-- block-2255 -->
7. Click Add/Modify button in the top right corner to add the Group call scenario. Make sure the Group call scenario is saved in Group Alias tree at top left.



<!-- block-2256 -->
'Multi Call Setting' 창을 보여주며, 'Group Alias' 부분에 'Group1 - FTP'가 선택되어 있고, 'Voice' 목록에는 '123 (Voice_QCC-VolLTE)', 'TEST_Alternation (Voice_Common)', 'voice_continuous (Voice_Common)', 'voice_idle (voice_Common)' 등이 있습니다. 'Scenario Name'은 'Group1 - FTP'로, 'Repeat'는 '



<!-- sec-0574 -->
## 2. Group Call Edit window appears.

<!-- block-2257 -->
8. Click OK, and the window turns back to AutoCall Scenario Setting window showing the new Group call scenario is added in AutoCall Alias tab.



<!-- block-2258 -->
'AutoCallScenarioSetting' 창을 보여주며, 'AutoCall Alias'가 'LicenseCheck'로 설정되어 있습니다. 'testmultical'과 'Group1 - FTP'가 목록에 있으며, 'Voiceecho(voice_org (Voice_Common)]'과 'YouTube(data youtube [YouTube])'가 그룹에 포함되어 있습니다. 오른쪽에는 'AutoCall Alias'가 'Group'로 설정되어 있으며,



<!-- sec-0576 block-2259 -->
## Configuring Multi Call Scenario

<!-- block-2260 -->
Multi Call scenario processes Autocall test for up to 5 calls one by one, based on the basic call scenarios pre-configured in AutoCall Setup window. For Multi call, Voice and App type Autocalls can be used but not the data type.

<!-- block-2261 -->
1. Click Create New Group call Scenario icon in AutoCall Scenario Setting window.



<!-- block-2266 -->
'AutoCallScenario Setting' 탭을 보여주며, 'AutoCall Alias' 셀렉터가 활성화되어 있습니다. 'Voice', 'App', 'AllScenario' 세부 항목들이 보이며, 'Voice_Common', 'Voice_Common', 'FTP_DL(AppFTP)', 'FTP_DL(AppFTP)', 'PING(AppPing)', 'YouTube(AppYouTube)', 'ETF_DL(AppFTP)', 'FTP_UL(AppFTP)', '



<!-- sec-0578 block-2267 -->
## 2. Multi Call Edit window appears.

<!-- block-2268 -->
'Multi Call Setting' 창을 보여주며, 'Multi Call Alias'와 'AutoCall Alias' 및 'App'의 항목을 포함하고 있습니다. 'Multi Call Alias' 항목에는 'multi call', 'App(App-FTP)', 'App(App-FTP-UpUpload)', 'App(App-IpRef( app) (App_iPef)', 'testmultical', 'App(App-FTP)', 'App(App-HTTP



<!-- sec-0579 -->
## 2. Multi Call Edit window appears.

<!-- block-2269 -->
3. AutoCall Alias field lists all AutoCall scenarios pre-configured in AutoCall Setup window. Detailed information of each scenario is displayed in the table at the bottom of AutoCall Alias field if clicked on an AutoCall scenario in the list.

<!-- block-2270 -->
4. Enter a Group call scenario name in Scenario Name entry field.

<!-- block-2271 -->
5. To configure, Drag and drop an AutoCall scenario from AutoCall Alias list at the lower left to each scenario field. Input values for Start Delay, Repeat and Repeat Interval if necessary.

<!-- block-2272 -->
6. Add Repeat count.

<!-- block-2273 -->
7. Select the checkboxes of the rest of the options if necessary.



<!-- block-2278 -->
'Mobile IP Packet(QC DPL, SS) with XCAL-Smart' 옵션을 'Off'으로 설정하고, 'Android TCP Dump' 옵션을 'Partial(100Byte)'로 설정하고 있습니다. 'Enable Logcat' 옵션에 'test'가 입력되어 있고, 'Airplane mode On/Off(Only first Call)' 부분에서는 'On to Off Time'을 'Sec' 단위



<!-- sec-0581 -->
## 8. Click Add/Modify button in the top right corner to add Scenario Name. Make sure the new Multi call scenario is saved in Multi Call Alias tree at the top left.

<!-- block-2279 -->
8. Click Add/Modify button in the top right corner to add Scenario Name. Make sure the new Multi call scenario is saved in Multi Call Alias tree at the top left.

<!-- block-2280 -->
'Multi Call Setting' 창을 보여주며, 'multi call' alias에 'app-FTP (App_FTP)', 'App(app-FTP-Upload (App_FTP))', 'App(app-IPerf (app) (App_IPerf))', 'voice_voice_org (Voice_Common)' 등이 포함되어 있습니다. 'Scenario Name' 열에는 'app-FTP (App_FTP)', 'app-FTP-Upload (



<!-- sec-0582 -->
## 9. Click OK, and the window turns back to AutoCall Scenario Setting window showing the new Multi call scenario is added in AutoCall Alias tab.

<!-- block-2281 -->
9. Click OK, and the window turns back to AutoCall Scenario Setting window showing the new Multi call scenario is added in AutoCall Alias tab.

<!-- block-2282 -->
'AutoCallScenario Setting' 창을 보여주며, 'AutoCall Alias'에 'MultiCall'이 선택되어 있습니다. 'MultiCall Scenario' 내에는 'app(supp-FTP(App_FTP)', 'app(supp-FTP-Upload(App_FTP)', 'app(supp-IPperf (app) (App_IPPerf))', 'Voice(voice_org (Voice_Common))' 등이 포함되어 있습니다. 'Auto



<!-- sec-0583 block-2283 -->
## Configuring AutoCall Common Options

<!-- block-2284 -->
Common options for AutoCall test are configured in AutoCall Scenario Setting window. Common options are applied for all call types.

<!-- block-2285 -->
1. When the configurations for all basic, Multi Session, Multi RAB call scenario are completed and click OK in AutoCall Setting window, the window turns back to



<!-- sec-0584 block-2290 -->
## AutoCall Scenario Setting window.

<!-- block-2291 -->
### 2. Configure AutoCall common options at the center of AutoCall Scenario Setting window.

<!-- block-2292 -->
AutoCall Scenario Setting 창을 보여주며, AutoCall Alias, AutoCall Alias, AutoCall Alias Alias, Multi Session, FTP Ping_Iperf 등이 표시되어 있습니다. 'AutoCall Logging Option' 옵션은 'All Scenarios'에 대한 'Additional Delay (Release End - Call End)' 5 Sec, 'Stop logging when autocall finished' ('Logging Wave Info')를 선택하고 있습니다. 'AutoCall Control Setting

<!-- block-2293 -->
3. Configure the call scheduler referring to the following sub-chapter.



<!-- sec-0585 block-2294 -->
## 4. Click Save.

<!-- block-2295 -->
### Configuring Call Scheduler

<!-- block-2296 -->
Now, all necessary configurations for AutoCall scenario per call type and for common options of AutoCall test are completed. AutoCall tests can be conducted both sequentially or simultaneously for one or multiple mobiles in accordance with the Call Scheduler assigning the pre-configured call scenarios per mobile port.



<!-- sec-0586 -->
## 1. Select AutoCall Alias tab at the top left of AutoCall Scenario Setting window.

<!-- block-2297 -->
1. Select AutoCall Alias tab at the top left of AutoCall Scenario Setting window.

<!-- block-2298 -->
AutoCallScenario 설정 화면을 보여주며, 'Autocall Alias' 탭이 활성화되어 있습니다. 'Autocall Alias'가 'LicenseCheck'로 설정되어 있고, 'MultiSession' 항목 중 'FTP_Ping_Iperf'가 활성화되어 있습니다. 'MultiSession Scenario Name'은 'FTP_DL(AppyFTP_DL), (Apply_HTTP), (Applying_IPdI), (



<!-- sec-0587 -->
## Configuring Call Scheduler

<!-- block-2303 -->
2. To allocate the pre-configured AutoCall scenario to each mobile port, drag and drop a call scenario from AutoCall Alias tree to a mobile port in Call Scheduler field at the right. To remove the selected call scenario in the mobile port, double-click the call scenario column.



<!-- block-2304 -->
'AutoCall Scenario Setting' 화면을 보여주며, 'AutoCall Alias' 탭에서 'Multi Session'과 'FTP_Ping_Iperf'가 표시되어 있습니다. 'Vol_TE_Ping'은 'Multi RAB' 아래에 위치하고, 'Mobile1' 설정에서 'Repeat'가 1임을 나타냅니다. 'Item' 1은 'Multi RAB'로, 'Scenario Name



<!-- sec-0589 -->
## Configuring Call Scheduler

<!-- block-2305 -->
3. If you are conducting an AutoCall test using multiple call scenarios sequentially for one mobile, allocate the pre-configured call scenarios from AutoCall Alias tree to the columns for a Mobile# port line by line. Sequence of call scenario can be changed by

<!-- block-2310 -->
using Up and Down arrow button.



<!-- block-2306 -->
AutoCall Setting Alias 및 Auto Alias 패널을 보여주며, 'Voice_Common (Voice_Common)' 항목이 선택되어 있습니다. 오른쪽에는 'Idle', 'Setup', 'T.Setup', 'Traffic', 'Call', 'Total' 열에 대한 정보가 표시되어 있으며, 'Destination'는 'Dialate Digit', 'Dial Up', 'Pick Up', 'CallEnd'로 설정되어 있습니다. 'All



<!-- sec-0591 -->
## Configuring Call Scheduler

<!-- block-2307 -->
4. If you are conducting an AutoCall test using multiple call scenarios in parallel for more than two mobiles, allocate the pre-configured call scenarios from AutoCall Alias tree to the columns for Mobile# port. Apply Row Button applies the scenario to the same row of the other mobile ports.



<!-- sec-0592 -->
## Configuring Call Scheduler

<!-- block-2313 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-2314 -->
5. Apply All button applies the combination of call scenario of the selected mobile port to the other mobile ports.

<!-- block-2315 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- block-2316 -->
'Apply All' 버튼이 가로로 위치하고, 'Mobile1'과 'Mobile2' 두 개의 셀에 'Repeat'가 1인 것을 보여줍니다. 'Num' 열에는 '1'과 '2'가 있고, 'Type' 열은 'Multi RAB'와 'Multi Session'입니다. 'Scenario Name' 열에는 'VoLTE_Ping'과 'FTP_Ping_iper



<!-- sec-0594 block-2317 -->
## 6. Configure mobile port options.

<!-- block-2318 -->
Option Description Click icon and [AutoCall Control Setting] window appears. AutoCall Control Setting icon Configure options for multiple mobiles at once in AutoCall Control Setting window. Repeat Configure how many times a call scenario to be repeated by each



<!-- sec-0595 -->
## 6. Configure mobile port options.

<!-- block-2323 -->
Option mobile. Sync Select enable or disable sync option. If it is configured to be [Enable], the mobile port is affected by [Sync] option setting. Keep Con. Keep a PPP connection between multiple PS calls. If it is not selected, XCAL releases PPP connection on every call. Network Type Select a network type, and Idle Start is proceeded only in the selected network type. e.x1) [LTE]Con. Call: XCAL starts Idle Start in LTE network, and then the following calls are proceeded in accordance with the call scenario and scheduler. e.x2) [LTE]Term. After RAT Change: XCAL starts Idle Start in LTE network and terminates test regardless of AutoCall test setting when RAT Change is encountered. Group When [Sync] is selected in [Port], XCAL proceeds AutoCall test per group.



<!-- sec-0596 block-2324 -->
## Starting AutoCall Test

<!-- block-2325 -->
Configurations of AutoCall scenario and scheduler are completed. AutoCall test is ready to start now.

<!-- block-2326 -->
1. When all settings are configured in AutoCall Scenario Setting window, click OK button.



<!-- block-2331 -->
AutoCall Scenario Setting 화면을 보여주며, AutoCall Alias 및 AutoCall Alias Logging Option 설정을 나타내고 있습니다. 'Multi Session', 'FTP_Ping_Iperf', 'Multi RAB', 'Voice(ont(Voice_Common))', 'Hfultset(Voice_Common)', 'ernt(Voice_Common)', 'FTP', 'Ping', 'Ping(Shell)', 'HTTP', 'SSH/SLJUS(Android)',



<!-- sec-0598 block-2332 -->
## 2. The Save logging files window appears.

<!-- block-2333 -->
'Save logging file (Free Space: 2584444.5 MB)'라는 창이 열려 있으며, '13' 폴더 안에 'Mobile1', 'Mobile1-Temp', 'Mobile2', 'Mobile2-Temp' 폴더와 'DR13101911-M1.drm', 'DR13101917-SL10191



<!-- sec-0599 -->
## 2. The Save logging files window appears.

<!-- block-2334 -->
3. Designate a directory to save log file, click Save.

<!-- block-2335 -->
4. AutoCall test is started, and Call Statistics (Current Scenario) window appears.



<!-- sec-0600 block-2336 -->
## Stopping AutoCall Test

<!-- block-2337 -->
AutoCall test is stopped as configured in AutoCall scenario automatically. However, you may terminate a call test while the test is in progress.

<!-- block-2338 -->
icon from Icon bar or go to main Menu bar – File – AutoCall

<!-- block-2339 -->
Click Call Stop

<!-- block-2340 -->
Stop. AutoCall test is terminated manually.



<!-- sec-0601 -->
## Stopping AutoCall Test

<!-- block-2343 -->
## R eal-Time Mapping

<!-- block-2344 -->
XCAL is able to show measurement data on map graphically in real-time when conducting a measurement project with a connection of a GPS receiver. XCAL’s real-time map displays major parameters, call events (Drop, Setup Fail, Success, and etc.), BTS/Repeater positions, serving lines, coverage, and etc. The intuitive graphic User Interface for real-time map enables you to visualize features in the map by configuring colors and shape of marks by data range.

<!-- block-2345 -->
This chapter explains how to (a) connect GPS receiver to XCAL, (b) open map files by map engines, and (c) start and manage XCAL real-time mapping window.

<!-- block-2346 -->
XCAL real-time map supports the following map engines: MapXtreme, Smart Map, TMS(Tile Map Service), Google Static Map, Google Map.



<!-- sec-0602 block-2347 -->
## Connecting a GPS Receiver

<!-- block-2348 -->
XCAL visualizes BTS, test mobile, measurement route, serving lines, etc. only when GPS receiver is connected to XCAL properly and transfers valid GPS data to XCAL.

<!-- block-2349 -->
To interface with a GPS receiver, connect a GPS receiver by

<!-- block-2350 -->
a. Using USB type GPS by connecting to XCAL installed in XCAL.

<!-- block-2351 -->
b. Conencting USB type GPS to host PC which is installed with XCAL program.

<!-- block-2352 -->
c. Using GPS information in the test UE currently synced to XCAL program.

<!-- block-2353 -->
d. Using GPS information in the Scanner currently synced to XCAL program.



<!-- sec-0603 block-2358 -->
## Using GPS Data in Test UE

<!-- block-2359 -->
To use GPS data of test UE, the GPS option should be activated inside of the test UE in advance, and configure GPS port in XCAL Port Setting.

<!-- block-2360 -->
In Port Setting window, select the checkbox of GPS, and select Mobile (XCAL – Smart) for Type.



<!-- block-2361 -->
GPS 설정 화면을 보여주며, 'Mobile (XCAL-Smart)'가 선택되어 있고, 'NMEA', 'Trimble', 'Pioneer', 'Coueii', 'TAIP(LN)', 'TIM-T' 등 다양한 포맷과 셋팅 옵션이 있습니다. 'Offset(m)'는 'Scanner 1'과 'Scanner 2'로 설정되어 있습니다. 'GPS' 옵션



<!-- sec-0605 block-2362 -->
## Using GPS Data in Scanner

<!-- block-2363 -->
To use GPS data of Scanner, configure GPS port in XCAL Port Setting.

<!-- block-2364 -->
In Port Setting window, select the checkbox of GPS, and select Scanner1 or Scanner2 for Type.



<!-- block-2365 -->
GPS 설정 화면을 보여주며, 'Mobile (XCAL-Smart)' 타입의 모바일 장치를 선택하고, 'Scanner 1'과 'Scanner 2'가 표시됩니다. Port은 NMEA, Baud는 Trimble, Flow Ctrl.은 Coueii, Time Sync.은 TAIP(LN)과 TIM-T로 설정되어 있습니다. Offset(m)는 'Scanner 1'



<!-- sec-0607 block-2366 -->
## Using USB GPS

<!-- block-2367 -->
To use GPS data through serial port of host PC, connect USB GPS to host PC, and configure GPS port in XCAL Port Setting. General USB type GPS supporting NMEA specifications can be connected.



<!-- sec-0608 -->
## Using USB GPS

<!-- block-2372 -->
1. Plug in GPS antenna connector to GPS port on XCAL Host PC.



<!-- block-2373 -->
'GP' 로고가 있는 검은색 플라스틱 모듈과 검은색 케이블이 연결된 모습을 보여줍니다. 케이블은 플러그와 연결되어 있으며, 모듈에는 'GP' 로고가 있고, 케이블에는 'GP'와 'green' 글자가 적혀 있습니다.



<!-- sec-0610 -->
## Using USB GPS

<!-- block-2374 -->
2. Install a GPS drvier which is provided with a purchase of GPS receiver, and configure COM port in Device Manager. COM Port information is automatically updated and configured in Port Setting - GPS Port. –

<!-- block-2375 -->
3. Check GPS in Port Setting. Select NMEA for Type and accurate GPS port.

<!-- block-2376 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-2377 -->
4. GPS status can be monitored in Device List in the left.



<!-- block-2378 -->
'Devices List' 탭에 'Mobile', 'Scanner', 'GPS (NMEA)'가 나열되어 있으며, 'Mobile'은 'Mobile 1 (SM-A546E)', 'Mobile 2', 'Mobile 3', 'Mobile 4', 'Mobile 5', 'Mobile 6'으로, 'Scanner'는 'Scanner 1', 'Scanner 2'로, 'GPS (NMEA)'는 초록



<!-- sec-0612 -->
## Using USB GPS

<!-- block-2379 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)



<!-- sec-0613 block-2384 -->
## Opening Map Files

<!-- block-2385 -->
XCAL real-time map supports the following map engines: MapXtreme (of MapInfo), Smart Map (free map engine), TMS(Tile Map Service), Google Static Map, Google Map. Install a Map Engine with a valid license, and configure in XCAL program for each Map Engine type in order to open Map files.

<!-- block-2386 -->
Go to Menu – File – Real Time Mapping or select Map

<!-- block-2395 -->
icon.



<!-- block-2387 -->
'Samsung'의 모바일 앱 화면을 보여주며, 지도 위에는 'Sane Guruji Marg', 'New Bornbayi Hospital', 'Navi Mumbai Sports Association', 'I.E.S High School', 'Navi Mumbai', 'Navyevan Hospital', 'Sector 17 Road', 'Sion:Panvel Highways', 'Vashi Flyover', 'Swami Pranavanandaji



<!-- sec-0615 block-2388 -->
## Smart Map

<!-- block-2389 -->
Smart Map theme can be changed.



<!-- block-2390 -->
두 개의 원으로 구성된 아이콘으로, 왼쪽은 '=='로, 오른쪽은 '=='로 표시되어 있습니다.



<!-- sec-0617 block-2391 -->
## 1. Click

<!-- block-2392 -->
LTE(A)dyQ 버튼, LTE(PC)Cell, Servi EAFRFCe(PC)Cell, Servi SFNPCe=0, Servi ASRPPCCe=0, Servi ASRPPAnd Av1(PC)Cell, Servi ASRPPAnd Av4(PC)Cell, Servi ASRQQPPC=0, Servi ASRQQRPPC=0, 포스코크,



<!-- block-2398 -->
'Map Properties' 창의 'Map layer' 부분에 'Theme | C:\Program Files (x86)\Smartmap\Theme\Map_Basic_Theme.SMT'라고 표시되어 있습니다. 'OK' 버튼과 'Cancel' 버튼이 하단에 있습니다.



<!-- sec-0619 -->
## 1. Click

<!-- block-2399 -->
2. To change the map layer theme, click icon and select mode. Smart Map offers

<!-- block-2400 -->
basic, nightmode, and gray modes.



<!-- block-2401 -->
'Theme' 폴더 안에 있는 4개의 파일로, 'Map_Basic_Theme.SMT', 'Map_NightMode.SMT', 'SmartMap.SMT', 'SmartMap_gray.SMT'가 있습니다.



<!-- sec-0621 -->
## 1. Click

<!-- block-2402 -->
3. Map files in *tab format can be imported to XCAL.

<!-- block-2403 -->
To import map file in *.tab format, click the icon for Theme, and select a *.tab file.

<!-- block-2404 -->
Click OK and the selected map files in mif or tab are overlaid to the existing map.



<!-- sec-0622 block-2405 -->
## MapXtreme

<!-- block-2406 -->
MapXtreme engine is provided with map files in *.tab format.

<!-- block-2407 -->
Map files in *.gst format can be imported to XCAL. Map files in *.tab can be

<!-- block-2408 -->
converted to *.gst format by using Geoset which is provided as a bundle with the purchase of MapXtreme engine from MapInfo.

<!-- block-2409 -->
Click Map Layer Property icon in the top left and check MapXtreme Engine selected.



<!-- block-2414 -->
'MapXtreme'를 선택하고, 'Tile Server'가 'OpenStreetMap'로 설정되어 있으며, 'Bing Map License Key'가 입력란에 비어있다. 'OK' 또는 'Cancel' 버튼이 하단에 있습니다.



<!-- sec-0624 -->
## If you want to change MapXtreme property, Click Layer Control icon at the right top.

<!-- block-2415 -->
If you want to change MapXtreme property, Click Layer Control icon at the right top.

<!-- block-2416 -->
'Real-Time Mapping' 화면을 보여주며, Samsung 기기의 5GNR/Samsung 측정 결과를 나타내고 있습니다. 지도에는 Jambul Marg, Turbehe Link Road, Sanpada Flyover, Sanpada S 등 주요 도로와 지점이 표시되어 있습니다. 화면 하단에는 시간, Global Cell ID(Serving), C-ID, eNBID



<!-- sec-0625 -->
## MapXtreme

<!-- block-2417 -->
Click on Layer control Icon, Layer control window is opened. You can add *.tab file.



<!-- block-2422 -->
'Layer Control' 창을 보여주며, 'Map' 탭에 'OSM_Roads' 레이어가 선택되어 있습니다. 'Zoom (window)'은 3.031mi, 'Map'은 12,982, 'Center of X'은 61.26,301m, 'window: Y'은 2162,80



<!-- sec-0627 block-2423 -->
## TMS (Tile Map Service)

<!-- block-2424 -->
TMS can be used to display map data from OpenStreetMap and Bing Map. License is required for Bing Map



<!-- block-2425 -->
'사건에는'와 '2명'이 그려져 있으며, '2명'은 서로 마주하고 있는 모습을 보여줍니다.



<!-- sec-0629 -->
## TMS (Tile Map Service)

<!-- block-2426 -->
icon in the top left and check TMS(Tile Map Service).

<!-- block-2427 -->
Click Map Layer Property

<!-- block-2428 -->
Then select OpenStreetMap.

<!-- block-2429 -->
TMS Map data will be displayed in the Real Time Mapping window.



<!-- block-2430 -->
'Map Properties' 창을 보여, 'Offset setting' 부분에서 'Longitude 0'과 'Latitude 0'을 입력하고, 'Map selection'에서 'TMS(Tile Map Service)'를 선택하고 있습니다. 'Map layer' 부분에서는 'OpenStreetMap'을 선택하고, 'Pre_Download'과 'Proxy Setting' 버튼이 있습니다. 'Bing Map(Roads)'는 선택되지 않았습니다. '



<!-- sec-0631 -->
## TMS download is also available. You can pre-download Map data for desired Long/Lat and use when you are offline.

<!-- block-2435 -->
실시간 맵핑크래밍 화면으로, Samsung 5GNR-S가 모델1로 설정되어 있습니다. 화면에는 지도가 표시되며, 지도 위에는 여러 위치에 노란색과 녹색의 표시가 있습니다. 노란색은 'LTE.Gi64h'로, 'HSPA-S', 'EDGE-S', 'Common-S', 'Android', 'Common',

<!-- block-2436 -->
TMS download is also available. You can pre-download Map data for desired Long/Lat and use when you are offline.



<!-- sec-0632 -->
## TMS (Tile Map Service)

<!-- block-2437 -->
1. Click on Pre- Download and Tile Map Downloader window is opened.

<!-- block-2438 -->
2. Enter desired Lon/Lat values and Click GO, related Map data will be displayed.

<!-- block-2439 -->
3. To pre download, Select Zoom Level & click RUN.



<!-- block-2440 -->
Current Zoom Level: 13, Title Map Downloader, LONG: 74.60809999999997, GO, Current Window Bounds, LAT: 19.917470000000000F, Specify LordLat Bounds of Window, West: 74.6208488952529, North: 19.



<!-- sec-0634 -->
## TMS (Tile Map Service)

<!-- block-2441 -->
Proxy Setting option is added in TMS map. You can use TMS map by Proxy server with the use of proxy URL and port.

<!-- block-2444 -->
.



<!-- sec-0635 block-2447 -->
## Google Static Map

<!-- block-2448 -->
Real Time Mapping supports Google Static Map. You can add desired map locations as Map models. Google Static Map only shows Map data in the range of added Long/Lat.

<!-- block-2449 -->
1. Click Map Layer Property icon in the top left and check Google Static Map option.

<!-- block-2450 -->
2. To add static map for desired location, click icon.

<!-- block-2451 -->
3. Google Static Map Setting window opens.

<!-- block-2452 -->
4. To create Map models, enter prompted values of Long/Lat etc. and click on Get Map and then OK.



<!-- sec-0636 -->
## 5. Select the created Map model and click on OK. The Map data for that particular map area is displayed in the Real Time Mapping window.

<!-- block-2453 -->
'Map Properties' 창에서 'Google Static Map'을 선택하고, 'Google Static Map Setting' 창에서 'Get Map' 버튼을 클릭합니다. 'Map Model'은 'mumbai'로 설정되어 있으며, 'Current GPS' 정보가 'Map Model: mumbai', 'Center Longitude: 72.992900', 'Center Latitude: 19.067700',

<!-- block-2454 -->
5. Select the created Map model and click on OK. The Map data for that particular map area is displayed in the Real Time Mapping window.



<!-- block-2459 -->
'Real-Time Mapping' 화면을 보여주며, Samsung 5GNR Samsung 기기의 LTE(Adv) 및 HSPA(Com) 등 다양한 모델과 앱의 목록이 표시되어 있습니다. 지도에는 'House of Laudo', 'Rahala House', 'Mahesh Lunwale', 'Reganex by Tunji', 'G-Square Business Park', 'Sargarda', 'V



<!-- sec-0638 block-2460 -->
## Google Map

<!-- block-2461 -->
카메라 모양의 아이콘과 함께 빨간색과 파란색의 두 개의 점이 표시되어 있습니다.



<!-- sec-0639 -->
## Google Map

<!-- block-2462 -->
Google Map engine can be used in Real Time Mapping. Click Map Layer Property

<!-- block-2463 -->
icon in the top left and check Google Map option. Input User ID & Password for authentication.



<!-- block-2464 -->
'Map Properties' 창의 'Map selection' 부분에서 'Google Map'이 선택되어 있으며, 'Map layer'에 'test24'가 입력되어 있고, 'Password'는 '*****'로 비밀번호가 입력되어 있습니다. 'Offset setting' 부분에서는 'Longitude'와 'Latitude'가 0으로 설정되어 있습니다. 'Map layer'의 'User ID'는 'test24'이고, 'Password



<!-- block-2469 -->
'Real-Time Mapping' 애플리케이션의 화면을 보여주며, Navi Mumbai의 지도를 표시하고 있습니다. 지도에는 'Jakkada Waterfalls', 'TATA MEMORIAL HOSPITAL', 'ADAI WATERFALL', 'Mart Kalamboli', 'TALOJA', 'Gadeshwar Dam', 'Bhagatrath N Be' 등의 위치가



<!-- sec-0642 block-2470 -->
## Image File

<!-- block-2471 -->
User desired image file can be imported and used as map image.

<!-- block-2472 -->
1. Go to Menu - File – Real Time Mapping or click Map

<!-- block-2473 -->
icon in the Icon bar.

<!-- block-2474 -->
icon in the Map window.

<!-- block-2475 -->
2. Select Map Layer Property

<!-- block-2476 -->
3. Select a file in Using image File in Map selection.



<!-- block-2477 -->
"Map Properties" 창에서 'Offset setting' 부분에 'Longitude 0'과 'Latitude 0'이 입력되어 있고, 'Map selection' 부분에서 'Using image file'가 선택되어 있으며, 사진에는 'C:\Users\abhi\OneDrive\Desktop\saddaD-local-trainssss.br'이라는 경로가 표시되어 있습니다.



<!-- sec-0644 -->
## Image File

<!-- block-2478 -->
4. Click OK, and the selected image file is applied as map image.



<!-- sec-0645 -->
## Image File

<!-- block-2483 -->
## Starting Real Time Mapping Window

<!-- block-2484 -->
This sub-chapter explains how to open and manage XCAL Real Time Mapping window.



<!-- sec-0646 block-2485 -->
## Monitoring Parameters in Map

<!-- block-2486 -->
1. To start XCAL real-time map, select main Menu bar File Real Time Mapping, or – – click Map icon from Icon bar.



<!-- sec-0647 block-2487 -->
## 2. Real Time Mapping window appears.

<!-- block-2488 -->
GPS 상태 정보, 지도 제어 Icon Bar, 파라미터 표, 파라미터 목록,.legend Display 및 Global Status Info를 포함하고 있습니다. 지도에는 'Mumbai', 'Thane', 'Kalyan Gumbuli', 'Uhlapurgar', 'Kulligan Badsegar'와 같은 위치가 표시되어 있으며, 파라미터 표에는 시간, Global Global EID(Enieng



<!-- sec-0648 -->
## 2. Real Time Mapping window appears.

<!-- block-2489 -->
Section Description Controls overall map options. Map Control Icon Bar - Scrolls and zooms in/out the map display. - Selects technologies to display in the map. [Map Property icon] - Selects map files by map engine. - Show/hide cell sites. - Manages color legend of BTS, Repeater, Coverage, Serving Line, call events, etc. Parameter List Selects parameters to be displayed in the map. Legend Display Shows legend color of the selected parameter.



<!-- sec-0649 -->
## 2. Real Time Mapping window appears.

<!-- block-2494 -->
Section Description Parameter Table Shows parameters in Parameter List in table. GPS Status Info Shows GPS coordinates (longitude, latitude) and speed of test mobile (km/h).

<!-- block-2495 -->
3. Select checkboxes for parameters from the Parameter List to graphically display in the map. Corresponding parameter data is displayed in map and Parameter Table in real-time.

<!-- block-2496 -->
4. Use Map Control Icons to control and manage measurement data, display properties,etc.



<!-- sec-0650 block-2497 -->
## Tracing Test Route in the Past in Map

<!-- block-2498 -->
Trace icon helps to extract GPS data from existing log files and display them on real time mapping window. It enables testing along the existing test route.

<!-- block-2499 -->
1. Select Enable Trace icon in Real Time Mapping window.



<!-- sec-0651 block-2500 -->
## 2. Load GPS Info window appears.

<!-- block-2501 -->
'Load GPS Info' 창과 'Extract GPS Info' 창을 보여줍니다. 'GPS File'와 'Modified Time'에 'Add', 'Delete', 'Up', 'Down', 'OK', 'Cancel' 버튼이 있습니다. 'Route Color'는 갈색과 파란색으로 설정되어 있으며, 'Distance'는 '40 m' (두 점 사이의 거리)입니다. 'Logging



<!-- sec-0652 -->
## 2. Load GPS Info window appears.

<!-- block-2502 -->
3. Click Add icon in Extract GPS Info. Select logging file to extract GPS information.



<!-- sec-0653 -->
## 2. Load GPS Info window appears.

<!-- block-2507 -->
4. Click Convert icon to create a file with GPS information. The status bar shows its progress. GPS information from more than one logging file can be extracted.

<!-- block-2508 -->
5. Click Add button. The converted GPS file is added to GPS File list.

<!-- block-2509 -->
6. Click OK.

<!-- block-2510 -->
7. Loaded GPS route is displayed with Route color selected above, in Real Time Mapping window.

<!-- block-2511 -->
Confirm start and end point of the route. (S/E)



<!-- block-2512 -->
'Real-Time Mapping' 화면을 보여주며, 지도 위에는 'Cherry Street', 'Race Street Expressway', 'Makenzie Street', 'Ludlow Street', 'Crestnut Street', 'Bee Ave', 'Chestnut Street', 'Wolseley', 'Municipal Street', 'Friend's Hospital', 'Dreemt University', 'Cherry Street', 'Byers Chapel', '



<!-- sec-0655 block-2513 -->
## Displaying BTS / Repeater / Serving Line /

<!-- block-2514 -->
### Coverage

<!-- block-2515 -->
Real Time Map import and display the actual location of BTS, Repeater, Serving Line, Coverage in map in real time. Especially coverage information is visualized in map by displaying the lines between test UE and BTS.

<!-- block-2516 -->
Map Layer Property icon in Map Control Icon bar enables show/hide BTS, Repeater, coverage, call events, serving lines, and etc.

<!-- block-2517 -->
Click Map Layer Property icon in the top left corner of Real Time Mapping window.

<!-- block-2518 -->
1. Map Properties window appears. Select the checkboxes of items to display in map.



<!-- block-2523 -->
'Map Properties' 창을 보여주며, BTS Shape가 'Fan'으로 설정되어 있습니다. Display Range는 50Km로 설정되어 있으며, Border Setting은 CDMA, EYDO, WCCMA, GSM, WIFI를 모두 Show하고 All Bands를 Show합니다. Border Width, Border Color, BTS Size, Label Gap은 모두 3, 3, 5, 5로 설정되어 있습니다. BTS



<!-- sec-0657 -->
## Coverage

<!-- block-2524 -->
2. Click OK.

<!-- block-2525 -->
3. Select main Menu bar Setting – BTS Manager. –

<!-- block-2526 -->
4. BTS Manager window appears.

<!-- block-2527 -->
5. Select technology of BTS to display in map from the combo box of BTS List, and click Import.



<!-- block-2528 -->
BTS Manager 창의 BTS List와 Sector List를 보여주며, Mode가 BTS로 설정되어 있습니다. BTS List에는 MME ID, eNB ID, eNB Name, Longitude, Latitude, Altitude, Height, Cell Size, I/O Type, In-Service, eNB Image 등 정보가 나열되어 있으며, Sector List에는 EARFCN, PCI, PCI Mod, Band, Azimuth, Angle, TAC, Cell



<!-- sec-0659 -->
## Coverage

<!-- block-2529 -->
> (표 — 표 영역에서 글자를 얻지 못했다, 이미지 오분류일 수 있다)

<!-- block-2530 -->
6. BTS Import Manager window appears. Import BTS information file in *.xls, *.xlsx, *.csv, *.ini, *.txt format.



<!-- block-2535 -->
Excel(*.xlsx)와 Excel(*.xlsxs)가 선택되어 있으며, 다음으로 'Comma separated(*.csv;.v;.ini)'와 'Tab separated(*.txt;*.ini)'가 나열되어 있습니다.



<!-- sec-0661 -->
## Coverage

<!-- block-2536 -->
Click New or Append button to add the imported BTS information to map.



<!-- block-2537 -->
'Real-Time Mapping'軟件의 화면으로, Navi Mumbai의 Sion-Panvel 고속도로와 Vashi Flyover 주변을 표시하고 있습니다. 화면에는 'Samsung', 'SGNR-S', 'LTE-S(Adr)', 'HSPA-S', 'EDGE-SE', 'Common-S', 'Androad', 'Common', 'Alarm / User Alarm' 등 모바일 기기의 목
