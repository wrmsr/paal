.text
.balign 16
.globl remat
remat:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -64
	sd s1, 0(sp)
	sd s2, 8(sp)
	sd s3, 16(sp)
	sd s4, 24(sp)
	sd s5, 32(sp)
	sd s6, 40(sp)
	mv s2, a2
	mv s5, a1
	mv s1, a0
	add s6, s1, 8
	li t0, 8
	sub s4, s1, t0
	li t0, 8
	sub a1, s1, t0
	add a0, s1, 8
	mv a7, a1
	mv a6, a0
	mv a5, s1
	mv a4, a1
	mv a3, a0
	mv a2, s1
	call sum8
	mv s3, a0
	bnez s5, .L2
	mv s6, s4
	add a0, s1, 8
	li t0, 8
	sub a2, s1, t0
	mv a7, s1
	mv a6, a0
	mv a5, a2
	mv a4, s1
	mv a3, a0
	mv a1, s1
	call sum8
	mv t0, a0
	j .L3
.L2:
	add a1, s1, 8
	li t0, 8
	sub a0, s1, t0
	mv a7, a1
	mv a6, a0
	mv a5, s1
	mv a4, a1
	mv a3, a0
	mv a2, s1
	call sum8
	mv t0, a0
.L3:
	add s4, s3, t0
	li s3, 0
.L4:
	li t0, 8
	sub a2, s1, t0
	add a1, s1, 8
	mv a7, s6
	mv a6, s1
	mv a5, a2
	mv a4, a1
	mv a3, s1
	mv a0, s1
	call sum8
	mv t0, a0
	add s5, s4, t0
	addw s3, s3, 1
	sltu t1, s3, s2
	beqz t1, .L6
	mv s4, s5
	j .L4
.L6:
	add a0, s4, t0
	ld s1, 0(sp)
	ld s2, 8(sp)
	ld s3, 16(sp)
	ld s4, 24(sp)
	ld s5, 32(sp)
	ld s6, 40(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type remat, @function
.size remat, .-remat
/* end function remat */

.section .note.GNU-stack,"",@progbits
