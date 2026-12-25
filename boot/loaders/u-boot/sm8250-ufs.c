// SPDX-License-Identifier: GPL-2.0-only
/*
 * SM8250 RPMh paths for UFS only. Based on Linux drivers/interconnect/qcom/sm8250.c
 * Copyright (c) 2020, The Linux Foundation. All rights reserved.
 */

#include <dm.h>
#include <interconnect-uclass.h>
#include <dt-bindings/interconnect/qcom,sm8250.h>
#include "icc-rpmh.h"

/* Graph IDs are global. The binding indices below are local to each NoC. */
enum {
	UFS_MEM = 1, A1_OUT, AGGRE1, SF_OUT, SF_IN, LLCC_OUT, LLCC_IN, EBI,
	APPS, GEM_OUT, GEM_IN, CNOC_OUT, CNOC_IN, UFS_CFG,
};

#define NODE(sym, key, nch, width, ...) \
	static struct qcom_icc_node sym = { \
		.name = #sym, .id = key, .channels = nch, .buswidth = width, \
		.links = { __VA_ARGS__ }, \
		.num_links = ARRAY_SIZE(((u16[]){ __VA_ARGS__ })), \
	}

NODE(xm_ufs_mem, UFS_MEM, 1, 8, A1_OUT);
NODE(qns_a1noc_snoc, A1_OUT, 1, 16, AGGRE1);
NODE(qnm_aggre1_noc, AGGRE1, 1, 16, SF_OUT);
NODE(qns_gemnoc_sf, SF_OUT, 1, 16, SF_IN);
NODE(qnm_snoc_sf, SF_IN, 1, 16, LLCC_OUT);
NODE(qns_llcc, LLCC_OUT, 4, 16, LLCC_IN);
NODE(llcc_mc, LLCC_IN, 4, 4, EBI);
NODE(ebi, EBI, 4, 4);

NODE(chm_apps, APPS, 2, 32, GEM_OUT);
NODE(qns_gem_noc_snoc, GEM_OUT, 1, 16, GEM_IN);
NODE(qnm_gemnoc, GEM_IN, 1, 16, CNOC_OUT);
NODE(qns_cnoc, CNOC_OUT, 1, 8, CNOC_IN);
NODE(qnm_snoc, CNOC_IN, 1, 8, UFS_CFG);
NODE(qhs_ufs_mem_cfg, UFS_CFG, 1, 4);

static struct qcom_icc_bcm acv = {
	.name = "ACV", .enable_mask = BIT(3), .num_nodes = 1, .nodes = { &ebi },
};
static struct qcom_icc_bcm mc0 = {
	.name = "MC0", .keepalive = true, .num_nodes = 1, .nodes = { &ebi },
};
static struct qcom_icc_bcm sh0 = {
	.name = "SH0", .keepalive = true, .num_nodes = 1, .nodes = { &qns_llcc },
};
static struct qcom_icc_bcm sh4 = {
	.name = "SH4", .num_nodes = 1, .nodes = { &chm_apps },
};
static struct qcom_icc_bcm sn0 = {
	.name = "SN0", .keepalive = true, .num_nodes = 1, .nodes = { &qns_gemnoc_sf },
};
static struct qcom_icc_bcm sn7 = {
	.name = "SN7", .num_nodes = 1, .nodes = { &qnm_aggre1_noc },
};
static struct qcom_icc_bcm sn11 = {
	.name = "SN11", .num_nodes = 1, .nodes = { &qnm_gemnoc },
};
static struct qcom_icc_bcm cn0 = {
	.name = "CN0", .keepalive = true, .num_nodes = 2,
	.nodes = { &qnm_snoc, &qhs_ufs_mem_cfg },
};

static struct qcom_icc_node * const aggre1[] = {
	[MASTER_UFS_MEM] = &xm_ufs_mem,
	[A1NOC_SNOC_SLV] = &qns_a1noc_snoc,
};
static struct qcom_icc_node * const system_nodes[] = {
	[A1NOC_SNOC_MAS] = &qnm_aggre1_noc,
	[SLAVE_SNOC_GEM_NOC_SF] = &qns_gemnoc_sf,
	[MASTER_GEM_NOC_SNOC] = &qnm_gemnoc,
	[SNOC_CNOC_SLV] = &qns_cnoc,
};
static struct qcom_icc_node * const gem[] = {
	[MASTER_SNOC_SF_MEM_NOC] = &qnm_snoc_sf,
	[SLAVE_LLCC] = &qns_llcc,
	[MASTER_AMPSS_M0] = &chm_apps,
	[SLAVE_GEM_NOC_SNOC] = &qns_gem_noc_snoc,
};
static struct qcom_icc_node * const mc[] = {
	[MASTER_LLCC] = &llcc_mc,
	[SLAVE_EBI_CH0] = &ebi,
};
static struct qcom_icc_node * const config_nodes[] = {
	[SNOC_CNOC_MAS] = &qnm_snoc,
	[SLAVE_UFS_MEM_CFG] = &qhs_ufs_mem_cfg,
};

static struct qcom_icc_bcm * const system_bcms[] = { &sn0, &sn7, &sn11 };
static struct qcom_icc_bcm * const gem_bcms[] = { &sh0, &sh4 };
static struct qcom_icc_bcm * const mc_bcms[] = { &acv, &mc0 };
static struct qcom_icc_bcm * const config_bcms[] = { &cn0 };

#define FABRIC(nodes_array, bcm_array) { \
	.nodes = nodes_array, .num_nodes = ARRAY_SIZE(nodes_array), \
	.bcms = bcm_array, .num_bcms = ARRAY_SIZE(bcm_array), \
}

static const struct qcom_icc_desc a1_desc = {
	.nodes = aggre1, .num_nodes = ARRAY_SIZE(aggre1),
};
static const struct qcom_icc_desc sys_desc = FABRIC(system_nodes, system_bcms);
static const struct qcom_icc_desc gem_desc = FABRIC(gem, gem_bcms);
static const struct qcom_icc_desc mc_desc = FABRIC(mc, mc_bcms);
static const struct qcom_icc_desc cfg_desc = FABRIC(config_nodes, config_bcms);

static const struct udevice_id sm8250_ufs_ids[] = {
	{ .compatible = "qcom,sm8250-aggre1-noc", .data = (ulong)&a1_desc },
	{ .compatible = "qcom,sm8250-system-noc", .data = (ulong)&sys_desc },
	{ .compatible = "qcom,sm8250-gem-noc", .data = (ulong)&gem_desc },
	{ .compatible = "qcom,sm8250-mc-virt", .data = (ulong)&mc_desc },
	{ .compatible = "qcom,sm8250-config-noc", .data = (ulong)&cfg_desc },
	{ }
};

U_BOOT_DRIVER(qnoc_sm8250_ufs) = {
	.name = "qnoc-sm8250-ufs",
	.id = UCLASS_INTERCONNECT,
	.of_match = sm8250_ufs_ids,
	.probe = qcom_icc_rpmh_probe,
	.bind = qcom_icc_rpmh_bind,
	.unbind = qcom_icc_rpmh_unbind,
	.ops = &qcom_icc_rpmh_ops,
	.plat_auto = sizeof(struct qcom_icc_provider),
};
