.text
.balign 16
.globl f
f:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -48
	sd s1, 0(sp)
	sd s2, 8(sp)
	sd s3, 16(sp)
	sd s4, 24(sp)
	ld t0, 0(a0)
	and t0, t0, 3
	xor t1, t0, 1
	snez t1, t1
	xor t1, t1, 0
	snez s2, t1
	xor t0, t0, 3
	snez s3, t0
	ld t1, 0(a1)
	add t0, s2, t1
	sd t0, 0(a0)
	addw t0, s3, 7
	sw t0, 0(a0)
	li t0, 0
	mv s1, t1
	mv s4, t1
	mv a7, t1
	mv a6, t1
	mv a5, t1
	mv a4, t1
	mv a3, t1
	mv a1, t1
	mv a0, t1
	mv t5, t1
	mv t4, t1
	mv t3, t1
.L1:
	slt t2, t0, a2
	beqz t2, .L3
	add t0, t0, 1
	mv t2, t1
	add t1, t1, s1
	add t2, t2, t3
	add t3, t3, t4
	add t4, t4, t5
	add t5, t5, a0
	add a0, a0, a1
	add a1, a1, a3
	add a3, a3, a4
	add a4, a4, a5
	add a5, a5, a6
	add a6, a6, a7
	add a7, a7, s4
	add s1, s4, s1
	mv s4, a7
	mv a7, a6
	mv a6, a5
	mv a5, a4
	mv a4, a3
	mv a3, a1
	mv a1, a0
	mv a0, t5
	mv t5, t4
	mv t4, t3
	mv t3, t2
	j .L1
.L3:
	mul t0, s2, t1
	add t0, t3, t0
	add t0, t4, t0
	add t0, t5, t0
	add t0, a0, t0
	add t0, a1, t0
	add t0, a3, t0
	add t0, a4, t0
	add t0, a5, t0
	add t0, a6, t0
	add t0, a7, t0
	add t0, s4, t0
	add t0, s1, t0
	add t0, t1, t0
	addw t1, s3, 1
	zext.w t1, t1
	add a0, t0, t1
	ld s1, 0(sp)
	ld s2, 8(sp)
	ld s3, 16(sp)
	ld s4, 24(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
