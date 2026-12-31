#!/bin//python

import sys
import argparse
import socket
import struct
import json
import logging
import requests
from datetime import datetime
import time




class ioMeterMulticastMonitor:
    def __init__(self, MCAST_GROUP, MCAST_PORT, logger):
        self.sock = None
        self.MCAST_GROUP=MCAST_GROUP
        self.MCAST_PORT=MCAST_PORT
        self.logger=logger

    def joinMCASTGroup(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        logger.debug(f"bind to MCAST_PORT {self.MCAST_PORT}")
        self.sock.bind(('', self.MCAST_PORT))

        membership = struct.pack(
            "4sL",
            socket.inet_aton(self.MCAST_GROUP),
            socket.INADDR_ANY,
        )
        logger.debug(f"MCAST_GROUP {self.MCAST_GROUP} struct {membership}")
        retval=self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
        logger.debug(f"finish join {retval}")
        return True

    #def readDataFromMultiCastGroup(self, group, port = 8080):
    def loopReadDataFromMultiCastGroup(self):
        while True:
            logger.debug(f"waiting for data")
            data, address = self.sock.recvfrom(2048)
            message=f"Received {data!r} from {address}"
            logger.debug(message)
            #print(message)
            try:
                msg = json.loads(data.decode("utf-8"))
            except ValueError:
                continue  # discard malformed datagram, keep the loop alive
            match msg.get("__typename"):
                case "iometer.reading.v1":
                    self.handle_reading(msg)
                case "iometer.status.v1":
                    self.handle_status(msg)

    def loopReadDataFromIOMeter(self, host):
        statusPath="/v1/status"
        readingPath="/v1/reading"
        stateStatus=False
        while True:
            time.sleep(1)
            logger.debug(f"waiting for data")
            try:
                if stateStatus is False:
                    data=self.getIOMeterData(host, statusPath)
                    if data is not None:
                        stateStatus=True
                else:
                    data=self.getIOMeterData(host, readingPath)
            except:
                pass

            if data is None:
                stateStatus=False

            message=f"Received {data!r} from {host}"
            logger.debug(message)
            #print(message)
            try:
                msg = data
#                msg = json.loads(data.decode("utf-8"))
            except ValueError:
                continue  # discard malformed datagram, keep the loop alive
            match msg.get("__typename"):
                case "iometer.reading.v1":
                    self.handle_reading(msg)
                case "iometer.status.v1":
                    self.handle_status(msg)

    def getIOMeterData(self, host, path):
        baseurl="http://"+host
        webData=requests.get(url=baseurl + path, timeout=1, verify=False)
        jsonData=None
        if webData.status_code != 200:
            print (f"request failed with {webData.status_code}")
            return None
        try:
            jsonData=webData.json()
        except:
            print ("Error reading data from ioMeter")
            return None
        return jsonData


    def handle_reading(self, data):
        self.logger.info(f"Data: {data}")
#        print (data)
        installationId=data["installationId"]
        logger.info(f"Installation Id: {installationId}")
        try:
            externalId=data["externalId"]
            logger.info(f"external Id: {externalId}")
        except:
            if 1 == 0:
                pass
        meter = data["meter"]
        if meter and meter["number"] is not None:
            number = meter["number"]
            if number:
                reading = meter["reading"]
                iso_utc_time = reading["time"]
                dt = datetime.fromisoformat(iso_utc_time)
                unix_timestamp = dt.timestamp()
                #  array of obis, value, unit datasets
                registers = reading["registers"]
                for r in registers:
                    obis = r["obis"]
                    value = r["value"]
                    unit = r["unit"]
                    message=f"{unix_timestamp}: {obis} = {value} # {unit} {iso_utc_time}"
                    print (message)
                    self.logger.debug(message)
                

    def handle_status(self, data):
        self.logger.info (f"Status: {data}")
        installationId=data["installationId"]
        logger.info(f"Installation Id: {installationId}")
        meter=data["meter"]
        if meter and meter["number"] is not None:
            logger.info(f"Meter Id: {meter['number']}")
        bridge=data["device"]["bridge"]
        if bridge and bridge["version"] is not None:
            logger.info(f"Bridge version: {bridge['version']}")
        core=data["device"]["core"]
        if core and core["connectionStatus"] is not None:
            logger.info(f"core connection status: {core['connectionStatus']}")
        
            if core["connectionStatus"] == "connected":
                logger.info(f"{core}")
                attachmentStatus=core["attachmentStatus"]
                for k,v in core.items():
                    message=f"{k} = {v}"
                    print (message)


def buildParser():
    parser = argparse.ArgumentParser(description="Read IOMeter data from multicastgroup.")
    parser.add_argument("-m", "--multicastIP", type=str, default="232.10.11.12", help="Multicast IP address")
    parser.add_argument("-p", "--port", type=int, default=8080, help="UDP port (default: 8080)")
    parser.add_argument("--host", type=str, default=None, help="specifiy ioMeter IP for direct reads per HTTP API")
    return parser

def main(argv=None):
    global logger
    logging.basicConfig(  format='%(asctime)s,%(msecs)d %(name)s - %(levelname)s - %(module)s - %(message)s',
                          datefmt='%Y-%m-%d %H:%M:%S',
                          level=logging.INFO,
                          handlers=[
                              #logging.FileHandler("%s/current.log" % (os.path.dirname(os.path.realpath(__file__)))),
                              logging.FileHandler("%s/ioMeter.log" % "/var/log"),
               #               logging.StreamHandler()
                          ]
                        )
    logger = logging.getLogger(__name__)
    logger.setLevel("DEBUG")

    arguments=buildParser().parse_args(argv)
    logger.info(f"Starting ioMeter multicast monitor")
    iom = ioMeterMulticastMonitor(MCAST_GROUP=arguments.multicastIP, MCAST_PORT=arguments.port, logger=logger)
    logger.info(f"joining multicastgroup {arguments.multicastIP} with port {arguments.port}")
#    host="192.168.2.32"


    if arguments.host is not None:
        retval = iom.loopReadDataFromIOMeter(host=arguments.host)
    else:
        logger.critical ("direct join failed! Exit!")
        return False

    if iom.joinMCASTGroup():
        #retval=iom.readDataFromMultiCastGroup(group=arguments.multicastIP,port=arguments.port)
        retval=iom.loopReadDataFromMultiCastGroup()
    else:
        logger.critical ("join failed! Exit!")
        return False
    return retval


# when the script is called from cmdline, then the __name__ variable holds the value "__main__" when the file is imported, it holdes the modules name aka filename so if will evaluted to false
if __name__ == "__main__":
    sys.exit(main())

